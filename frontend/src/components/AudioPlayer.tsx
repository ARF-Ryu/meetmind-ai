"use client";

import React, { useEffect, useState } from "react";
import { Pause, Play, RotateCcw, Volume2 } from "lucide-react";
import { BACKEND_ORIGIN, formatTimestamp } from "@/lib/api";

interface AudioPlayerProps {
  audioUrl: string;
  title: string;
  audioRef: React.RefObject<HTMLAudioElement | null>;
  currentTime: number;
  onTimeUpdate: (time: number) => void;
  pendingSeekTime: number | null;
  onPendingSeekConsumed: () => void;
}

export default function AudioPlayer({
  audioUrl,
  title,
  audioRef,
  currentTime,
  onTimeUpdate,
  pendingSeekTime,
  onPendingSeekConsumed,
}: AudioPlayerProps) {
  const [isPlaying, setIsPlaying] = useState(false);
  const [duration, setDuration] = useState(0);
  const [playbackRate, setPlaybackRate] = useState(1);

  const fullSrc = audioUrl.startsWith("http")
    ? audioUrl
    : `${BACKEND_ORIGIN}${audioUrl}`;

  useEffect(() => {
    setIsPlaying(false);
    setDuration(0);
  }, [fullSrc]);

  const togglePlay = () => {
    const el = audioRef.current;
    if (!el) return;
    if (el.paused) {
      el.play().catch(() => {});
    } else {
      el.pause();
    }
  };

  const handleSeek = (e: React.ChangeEvent<HTMLInputElement>) => {
    const nextTime = Number(e.target.value);
    if (audioRef.current) {
      audioRef.current.currentTime = nextTime;
      onTimeUpdate(nextTime);
    }
  };

  const cycleSpeed = () => {
    const rates = [1, 1.25, 1.5, 2];
    const next = rates[(rates.indexOf(playbackRate) + 1) % rates.length];
    setPlaybackRate(next);
    if (audioRef.current) {
      audioRef.current.playbackRate = next;
    }
  };

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <audio
        ref={audioRef}
        src={fullSrc}
        preload="metadata"
        onPlay={() => setIsPlaying(true)}
        onPause={() => setIsPlaying(false)}
        onEnded={() => setIsPlaying(false)}
        onTimeUpdate={(e) => onTimeUpdate(e.currentTarget.currentTime)}
        onLoadedMetadata={(e) => {
          const el = e.currentTarget;
          setDuration(el.duration || 0);
          el.playbackRate = playbackRate;
          if (pendingSeekTime !== null) {
            el.currentTime = pendingSeekTime;
            onTimeUpdate(pendingSeekTime);
            el.play().catch(() => {});
            onPendingSeekConsumed();
          }
        }}
      />

      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={togglePlay}
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-white transition hover:bg-indigo-700"
          title={isPlaying ? "Jeda" : "Putar"}
        >
          {isPlaying ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4 ml-0.5" />}
        </button>

        <button
          type="button"
          onClick={() => {
            if (audioRef.current) {
              audioRef.current.currentTime = Math.max(0, currentTime - 5);
            }
          }}
          className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50"
          title="Mundur 5 detik"
        >
          <RotateCcw className="h-4 w-4" />
        </button>

        <div className="min-w-[180px] flex-1">
          <div className="mb-1 flex items-center justify-between text-xs text-slate-500">
            <span className="truncate font-medium text-slate-700">{title}</span>
            <span className="font-mono">
              {formatTimestamp(currentTime)} / {formatTimestamp(duration)}
            </span>
          </div>
          <input
            type="range"
            min={0}
            max={duration || 100}
            step={0.1}
            value={currentTime}
            onChange={handleSeek}
            className="h-1.5 w-full cursor-pointer appearance-none rounded-lg bg-slate-200 accent-indigo-600"
          />
        </div>

        <button
          type="button"
          onClick={cycleSpeed}
          className="rounded-lg border border-slate-200 px-2.5 py-1.5 font-mono text-xs font-semibold text-slate-700 hover:bg-slate-50"
          title="Kecepatan pemutaran"
        >
          {playbackRate}x
        </button>

        <Volume2 className="hidden h-4 w-4 text-slate-400 sm:block" />
      </div>
    </div>
  );
}