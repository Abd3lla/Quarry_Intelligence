"use client";

import { useState } from "react";
import useSWR from "swr";
import { useRouter } from "next/navigation";
import { MapPin, Search, ChevronRight, Loader2, Server, ArrowLeft, ArrowRight, AlertCircle } from "lucide-react";
import { cn } from "../lib/utils";

const fetcher = (url: string) => fetch(url).then((res) => res.json());

function formatDate(iso: string) {
  // Handles format: 2026-06-21T19:38:53.911475+00:00Z (trailing Z after offset)
  const normalized = iso.replace(/\+00:00Z$/, "Z").replace(/\+00:00$/, "Z");
  const d = new Date(normalized);
  return isNaN(d.getTime()) ? iso : d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

export default function Dashboard() {
  const router = useRouter();
  const [lat, setLat] = useState("38.9342");
  const [lon, setLon] = useState("-104.8886");
  const [radius, setRadius] = useState("1");
  const [maxUsdCost, setMaxUsdCost] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [skip, setSkip] = useState(0);
  const limit = 9;

  const { data: jobData, mutate } = useSWR(`/api/jobs?skip=${skip}&limit=${limit}`, fetcher, { refreshInterval: 5000 });
  const { data: health } = useSWR("/api/health", fetcher, { refreshInterval: 60000 });

  const validate = () => {
    const errs: Record<string, string> = {};
    const latN = parseFloat(lat);
    const lonN = parseFloat(lon);
    const radN = parseFloat(radius);
    const costN = maxUsdCost !== "" ? parseFloat(maxUsdCost) : null;

    if (isNaN(latN)) errs.lat = "Required.";
    else if (latN < -90 || latN > 90) errs.lat = "Must be between −90 and 90.";

    if (isNaN(lonN)) errs.lon = "Required.";
    else if (lonN < -180 || lonN > 180) errs.lon = "Must be between −180 and 180.";

    if (isNaN(radN)) errs.radius = "Required.";
    else if (radN <= 0) errs.radius = "Must be greater than 0.";

    if (costN !== null && (isNaN(costN) || costN < 0)) errs.maxUsdCost = "Must be a positive number.";

    return errs;
  };

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const errs = validate();
    if (Object.keys(errs).length > 0) { setErrors(errs); return; }
    setErrors({});
    setIsSubmitting(true);
    try {
      const body: Record<string, number> = {
        latitude: parseFloat(lat),
        longitude: parseFloat(lon),
        radius_km: parseFloat(radius),
      };
      if (maxUsdCost !== "") body.max_usd_cost = parseFloat(maxUsdCost);
      const res = await fetch("/api/jobs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      mutate();
      setIsSubmitting(false);
    } catch (error) {
      console.error(error);
      setIsSubmitting(false);
    }
  };

  const total = jobData?.total ?? 0;
  const totalPages = total > 0 ? Math.ceil(total / limit) : 1;
  const currentPage = Math.floor(skip / limit) + 1;
  const hasPrev = skip > 0;
  const hasNext = currentPage < totalPages;

  return (
    <div className="grid gap-8 lg:grid-cols-3">
      {/* Left Column */}
      <div className="lg:col-span-1 flex flex-col gap-5">

        {/* Health Widget */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-slate-700 flex items-center gap-2">
              <Server size={15} className="text-slate-400" /> System Health
            </h2>
            <span className={cn(
              "flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold",
              health?.status === "ok" ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"
            )}>
              <span className={cn("h-1.5 w-1.5 rounded-full", health?.status === "ok" ? "bg-emerald-500 animate-pulse" : "bg-amber-500")} />
              {health?.status ?? "connecting"}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-xl bg-slate-50 border border-slate-100 p-3">
              <div className="text-[11px] font-medium text-slate-400 uppercase tracking-wider mb-1">Queue Depth</div>
              <div className="text-2xl font-bold text-slate-900">{health?.queue_depth ?? "—"}</div>
            </div>
            <div className="rounded-xl bg-slate-50 border border-slate-100 p-3">
              <div className="text-[11px] font-medium text-slate-400 uppercase tracking-wider mb-1">Error Rate</div>
              <div className={cn("text-2xl font-bold", (health?.recent_error_rate || 0) > 0.1 ? "text-red-600" : "text-emerald-600")}>
                {health ? `${(health.recent_error_rate * 100).toFixed(1)}%` : "—"}
              </div>
            </div>
          </div>
        </div>

        {/* Create Job Form */}
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="mb-5">
            <h2 className="text-base font-semibold text-slate-900">New Extraction</h2>
            <p className="text-sm text-slate-400 mt-0.5">Scan an area for active quarry sites.</p>
          </div>
          <form onSubmit={onSubmit} className="space-y-4" noValidate>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-600">Latitude</label>
                <input type="number" step="any" value={lat}
                  onChange={(e) => { setLat(e.target.value); setErrors(p => ({ ...p, lat: "" })); }}
                  className={cn("w-full rounded-lg border bg-slate-50 px-3 py-2 text-sm text-slate-900 focus:bg-white focus:ring-2 outline-none transition",
                    errors.lat ? "border-red-400 focus:border-red-400 focus:ring-red-100" : "border-slate-200 focus:border-indigo-500 focus:ring-indigo-100")} />
                {errors.lat && <p className="text-[11px] text-red-500">{errors.lat}</p>}
              </div>
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-600">Longitude</label>
                <input type="number" step="any" value={lon}
                  onChange={(e) => { setLon(e.target.value); setErrors(p => ({ ...p, lon: "" })); }}
                  className={cn("w-full rounded-lg border bg-slate-50 px-3 py-2 text-sm text-slate-900 focus:bg-white focus:ring-2 outline-none transition",
                    errors.lon ? "border-red-400 focus:border-red-400 focus:ring-red-100" : "border-slate-200 focus:border-indigo-500 focus:ring-indigo-100")} />
                {errors.lon && <p className="text-[11px] text-red-500">{errors.lon}</p>}
              </div>
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-slate-600">Radius (km)</label>
              <input type="number" step="any" value={radius}
                onChange={(e) => { setRadius(e.target.value); setErrors(p => ({ ...p, radius: "" })); }}
                className={cn("w-full rounded-lg border bg-slate-50 px-3 py-2 text-sm text-slate-900 focus:bg-white focus:ring-2 outline-none transition",
                  errors.radius ? "border-red-400 focus:border-red-400 focus:ring-red-100" : "border-slate-200 focus:border-indigo-500 focus:ring-indigo-100")} />
              {errors.radius && <p className="text-[11px] text-red-500">{errors.radius}</p>}
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-slate-600">
                Max Cost (USD)
                <span className="ml-1.5 text-slate-400 font-normal">— optional</span>
              </label>
              <div className="relative">
                <span className="absolute left-3 top-1/2 -translate-y-1/2 text-sm text-slate-400 pointer-events-none">$</span>
                <input type="number" step="any" min="0" placeholder="no limit" value={maxUsdCost}
                  onChange={(e) => { setMaxUsdCost(e.target.value); setErrors(p => ({ ...p, maxUsdCost: "" })); }}
                  className={cn("w-full rounded-lg border bg-slate-50 pl-7 pr-3 py-2 text-sm text-slate-900 placeholder-slate-300 focus:bg-white focus:ring-2 outline-none transition",
                    errors.maxUsdCost ? "border-red-400 focus:border-red-400 focus:ring-red-100" : "border-slate-200 focus:border-indigo-500 focus:ring-indigo-100")} />
              </div>
              {errors.maxUsdCost && <p className="text-[11px] text-red-500">{errors.maxUsdCost}</p>}
            </div>
            <button type="submit" disabled={isSubmitting}
              className="mt-2 flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:opacity-60 disabled:cursor-not-allowed cursor-pointer">
              {isSubmitting ? <Loader2 className="animate-spin" size={16} /> : <Search size={16} />}
              {isSubmitting ? "Initiating…" : "Start Extraction"}
            </button>
          </form>
        </div>
      </div>

      {/* Right Column: Jobs */}
      <div className="lg:col-span-2">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Recent Extractions</h2>
            {total > 0 && <p className="text-xs text-slate-400 mt-0.5">{total} jobs total</p>}
          </div>
          <div className="flex items-center gap-2">
            <button
              disabled={!hasPrev}
              onClick={() => setSkip(skip - limit)}
              className={cn(
                "p-1.5 rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 transition",
                !hasPrev && "opacity-40 cursor-not-allowed pointer-events-none"
              )}
            >
              <ArrowLeft size={15} />
            </button>
            <span className="text-xs font-medium text-slate-500 tabular-nums">
              {currentPage} / {totalPages}
            </span>
            <button
              disabled={!hasNext}
              onClick={() => setSkip(skip + limit)}
              className={cn(
                "p-1.5 rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 transition",
                !hasNext && "opacity-40 cursor-not-allowed pointer-events-none"
              )}
            >
              <ArrowRight size={15} />
            </button>
          </div>
        </div>

        <div className="flex flex-col gap-2.5">
          {!jobData && (
            <div className="animate-pulse space-y-2.5">
              {[1, 2, 3, 4].map(i => <div key={i} className="h-[72px] w-full rounded-xl bg-slate-100" />)}
            </div>
          )}
          {jobData?.jobs?.length === 0 && (
            <div className="flex flex-col items-center justify-center py-16 text-slate-400">
              <AlertCircle size={28} className="mb-2 opacity-40" />
              <p className="text-sm">No extractions yet. Start one on the left.</p>
            </div>
          )}
          {jobData?.jobs?.map((job: any) => (
            <div
              key={job.id}
              onClick={() => router.push(`/jobs/${job.id}`)}
              className="group flex cursor-pointer items-center justify-between rounded-xl border border-slate-200 bg-white px-4 py-3.5 shadow-sm transition-all hover:border-indigo-300 hover:shadow-md"
            >
              <div className="flex items-center gap-3.5">
                <div className={cn(
                  "flex h-9 w-9 shrink-0 items-center justify-center rounded-full",
                  job.status === "completed" ? "bg-emerald-50 text-emerald-600" :
                  job.status === "failed" ? "bg-red-50 text-red-600" : "bg-amber-50 text-amber-600"
                )}>
                  {job.status === "running" || job.status === "pending"
                    ? <Loader2 className="animate-spin" size={16} />
                    : job.status === "failed" ? <AlertCircle size={16} /> : <MapPin size={16} />}
                </div>
                <div>
                  <div className="text-sm font-semibold text-slate-900 tabular-nums">
                    {job.latitude}, {job.longitude}
                  </div>
                  <div className="text-xs text-slate-400 mt-0.5">
                    {job.radius_km} km radius · {formatDate(job.created_at)}
                    {job.result_count != null && ` · ${job.result_count} sites`}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-3">
                <span className={cn(
                  "rounded-full px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wide",
                  job.status === "completed" ? "bg-emerald-50 text-emerald-700" :
                  job.status === "failed" ? "bg-red-50 text-red-700" : "bg-amber-50 text-amber-700"
                )}>
                  {job.status}
                </span>
                <ChevronRight className="text-slate-300 group-hover:text-indigo-500 transition" size={18} />
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}