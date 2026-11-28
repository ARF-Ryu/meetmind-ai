import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import HTTPException
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models import ActionItemModel, Meeting
from app.schemas.rag_agent import (
    AgentExecuteRequest,
    AgentExecuteResponse,
    ToolCallTrace,
)

logger = logging.getLogger(__name__)

AGENT_TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "create_github_issue",
            "description": "Membuat GitHub Issue untuk tugas teknis, engineering, bug, atau pengembangan fitur.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Judul singkat issue"},
                    "body": {
                        "type": "string",
                        "description": "Deskripsi lengkap issue beserta konteks rapat dan kutipan sumber",
                    },
                    "labels": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Label issue seperti ['action-item', 'high-priority']",
                    },
                },
                "required": ["title", "body", "labels"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_notion_task",
            "description": "Menambahkan tugas operasional, produk, atau koordinasi tim ke database Notion.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Nama tugas di Notion"},
                    "assignee": {"type": "string", "description": "Penanggung jawab tugas"},
                    "deadline": {"type": "string", "description": "Tenggat waktu"},
                    "priority": {"type": "string", "enum": ["low", "medium", "high"]},
                    "source_quote": {"type": "string", "description": "Kutipan bukti dari rapat"},
                },
                "required": ["title", "assignee", "deadline", "priority", "source_quote"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "draft_followup_email",
            "description": "Membuat draf email tindak lanjut untuk komunikasi eksternal, klien, atau pengingat rapat.",
            "parameters": {
                "type": "object",
                "properties": {
                    "recipient_name": {"type": "string", "description": "Nama atau peran penerima email"},
                    "subject": {"type": "string", "description": "Subjek email yang profesional"},
                    "body": {"type": "string", "description": "Isi email tindak lanjut"},
                },
                "required": ["recipient_name", "subject", "body"],
            },
        },
    },
]


class ActionAgentService:
    def __init__(self) -> None:
        self.llm = AsyncOpenAI(
            base_url=settings.LLM_BASE_URL,
            api_key=settings.LLM_API_KEY,
        )

    async def _run_github_tool(self, args: dict) -> tuple[str, str, dict]:
        if settings.GITHUB_TOKEN and settings.GITHUB_REPO:
            url = f"https://api.github.com/repos/{settings.GITHUB_REPO}/issues"
            headers = {
                "Authorization": f"Bearer {settings.GITHUB_TOKEN}",
                "Accept": "application/vnd.github+json",
            }
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    url,
                    headers=headers,
                    json={
                        "title": args["title"],
                        "body": args["body"],
                        "labels": args.get("labels", []),
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                html_url = data["html_url"]
                return "live", html_url, {"issue_number": data["number"], "url": html_url}

        # Mode Dry-Run jika token belum diisi
        fake_id = uuid.uuid4().hex[:6]
        sim_url = f"https://github.com/dry-run/repo/issues/{fake_id}"
        return (
            "dry_run",
            sim_url,
            {
                "note": "GITHUB_TOKEN/GITHUB_REPO belum diisi di .env; simulasi payload berhasil dibuat.",
                "simulated_issue_url": sim_url,
                "payload": args,
            },
        )

    async def _run_notion_tool(self, args: dict) -> tuple[str, str, dict]:
        if settings.NOTION_TOKEN and settings.NOTION_DATABASE_ID:
            url = "https://api.notion.com/v1/pages"
            headers = {
                "Authorization": f"Bearer {settings.NOTION_TOKEN}",
                "Notion-Version": "2022-06-28",
                "Content-Type": "application/json",
            }
            payload = {
                "parent": {"database_id": settings.NOTION_DATABASE_ID},
                "properties": {
                    "Name": {"title": [{"text": {"content": args["title"]}}]},
                },
                "children": [
                    {
                        "object": "block",
                        "type": "paragraph",
                        "paragraph": {
                            "rich_text": [
                                {
                                    "type": "text",
                                    "text": {
                                        "content": (
                                            f"Assignee: {args['assignee']} | Deadline: {args['deadline']} | "
                                            f"Priority: {args['priority']}\nBukti Rapat: \"{args['source_quote']}\""
                                        )
                                    },
                                }
                            ]
                        },
                    }
                ],
            }
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
                page_url = data.get("url", "https://notion.so")
                return "live", page_url, {"page_id": data["id"], "url": page_url}

        fake_id = uuid.uuid4().hex[:8]
        sim_url = f"https://www.notion.so/dry-run-task-{fake_id}"
        return (
            "dry_run",
            sim_url,
            {
                "note": "NOTION_TOKEN/NOTION_DATABASE_ID belum diisi di .env; simulasi task berhasil dibuat.",
                "simulated_notion_url": sim_url,
                "payload": args,
            },
        )

    async def _run_email_tool(self, args: dict) -> tuple[str, str, dict]:
        drafts_dir = Path("storage/drafts")
        drafts_dir.mkdir(parents=True, exist_ok=True)
        filename = f"email_draft_{uuid.uuid4().hex[:8]}.md"
        draft_path = drafts_dir / filename

        content = (
            f"# Draft Email Tindak Lanjut\n"
            f"- **Kepada:** {args['recipient_name']}\n"
            f"- **Subjek:** {args['subject']}\n"
            f"- **Dibuat pada:** {datetime.now(timezone.utc).isoformat()}\n\n"
            f"---\n\n{args['body']}\n"
        )
        draft_path.write_text(content, encoding="utf-8")
        local_uri = f"file://{draft_path.as_posix()}"
        return (
            "live",
            local_uri,
            {"saved_draft_path": str(draft_path), "subject": args["subject"]},
        )

    async def execute_approved_action(
        self,
        db: AsyncSession,
        item_id: int,
        request: AgentExecuteRequest,
    ) -> AgentExecuteResponse:
        item = await db.get(ActionItemModel, item_id)
        if not item:
            raise HTTPException(status_code=404, detail="Action item tidak ditemukan.")

        # PENJAGAAN KETAT HUMAN-IN-THE-LOOP (Sesuai Bagian 5 PRD)
        if item.status != "approved":
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Kebijakan Human-in-the-Loop: Action item berstatus '{item.status}'. "
                    "Ubah status menjadi 'approved' via PATCH /review sebelum mengeksekusi AI Agent."
                ),
            )

        meeting = await db.get(Meeting, item.meeting_id)
        meeting_title = meeting.title if meeting else "Rapat"

        tool_choice_map = {
            "auto": "auto",
            "github": {"type": "function", "function": {"name": "create_github_issue"}},
            "notion": {"type": "function", "function": {"name": "create_notion_task"}},
            "email": {"type": "function", "function": {"name": "draft_followup_email"}},
        }

        prompt = (
            f"Eksekusi tindak lanjut berikut menggunakan tool yang paling sesuai:\n"
            f"- Asal Rapat: {meeting_title}\n"
            f"- Tugas: {item.task}\n"
            f"- Penanggung Jawab (Assignee): {item.assignee}\n"
            f"- Tenggat Waktu: {item.deadline or 'Tidak disebutkan'}\n"
            f"- Prioritas: {item.priority}\n"
            f"- Kutipan Bukti Rapat (detik {item.timestamp_start}s): \"{item.source_quote}\"\n"
            f"- Instruksi Tambahan: {request.extra_instructions or 'Tidak ada'}"
        )

        completion = await self.llm.chat.completions.create(
            model=settings.LLM_MODEL,
            temperature=0.1,
            tools=AGENT_TOOLS_SCHEMA,
            tool_choice=tool_choice_map[request.target_tool],
            messages=[
                {
                    "role": "system",
                    "content": "Anda adalah AI Operations Agent. Panggil fungsi tool yang tepat berdasarkan detail tugas rapat.",
                },
                {"role": "user", "content": prompt},
            ],
        )

        message = completion.choices[0].message
        if not message.tool_calls:
            raise HTTPException(
                status_code=502,
                detail="Model LLM tidak menghasilkan tool_call yang valid. Coba pilih target_tool secara eksplisit.",
            )

        tool_call = message.tool_calls[0]
        fn_name = tool_call.function.name
        fn_args = json.loads(tool_call.function.arguments)

        if fn_name == "create_github_issue":
            mode, external_url, output = await self._run_github_tool(fn_args)
        elif fn_name == "create_notion_task":
            mode, external_url, output = await self._run_notion_tool(fn_args)
        elif fn_name == "draft_followup_email":
            mode, external_url, output = await self._run_email_tool(fn_args)
        else:
            raise HTTPException(status_code=400, detail=f"Tool '{fn_name}' tidak dikenali.")

        previous_status = item.status
        item.status = "exported"
        item.external_url = external_url
        await db.commit()
        await db.refresh(item)

        return AgentExecuteResponse(
            action_item_id=item.id,
            previous_status=previous_status,
            new_status=item.status,
            external_url=external_url,
            agent_summary=f"Berhasil mengeksekusi '{item.task}' melalui tool '{fn_name}' ({mode}).",
            tool_trace=ToolCallTrace(
                tool_name=fn_name,
                arguments=fn_args,
                mode=mode,
                output=output,
            ),
        )