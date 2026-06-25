"use client";

import { useState } from "react";
import useSWR from "swr";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft, CheckCircle2, ShieldAlert, Loader2, MapPin, Layers, ArrowRight, Search, X, Hash, Calendar, Tag, Zap, DollarSign, Clock, Cpu } from "lucide-react";
import { cn } from "../../../lib/utils";

const fetcher = (url: string) => fetch(url).then((res) => res.json());

function parseDate(iso: string) {
    const normalized = iso.replace(/\+00:00Z$/, "Z").replace(/\+00:00$/, "Z");
    const d = new Date(normalized);
    return isNaN(d.getTime()) ? iso : d;
}

function formatDate(iso: string) {
    const d = parseDate(iso);
    if (typeof d === "string") return d;
    return d.toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

function ConfidenceBar({ value }: { value: number }) {
    return (
        <div className="h-1 w-full rounded-full bg-slate-100 overflow-hidden">
            <div
                className={cn("h-full rounded-full", value > 0.7 ? "bg-emerald-500" : value > 0.4 ? "bg-amber-400" : "bg-red-400")}
                style={{ width: `${value * 100}%` }}
            />
        </div>
    );
}

export default function JobResult() {
    const params = useParams();
    const router = useRouter();
    const jobId = params.id as string;
    const [skip, setSkip] = useState(0);
    const [searchInput, setSearchInput] = useState("");
    const [activeQuery, setActiveQuery] = useState("");
    const [statusFilter, setStatusFilter] = useState("");
    const limit = 18;

    const { data: job } = useSWR(`/api/jobs/${jobId}`, fetcher, {
        refreshInterval: (data) =>
            data && (data.status === "completed" || data.status === "failed") ? 0 : 2000,
    });

    let sitesUrl = `/api/sites?job_id=${jobId}&skip=${skip}&limit=${limit}`;
    if (activeQuery) sitesUrl += `&q=${encodeURIComponent(activeQuery)}`;
    if (statusFilter) sitesUrl += `&status=${encodeURIComponent(statusFilter)}`;

    const { data: sites } = useSWR(job?.status === "completed" ? sitesUrl : null, fetcher);

    const firstSite = sites?.[0];
    const runMeta = firstSite?.run_metadata;
    const metrics = job?.metrics;

    if (!job) return <div className="py-20 text-center text-sm text-slate-400 animate-pulse">Loading extraction data…</div>;

    const totalPages = Math.ceil((job.result_count || 0) / limit);
    const currentPage = Math.floor(skip / limit) + 1;
    const hasPrev = skip > 0;
    const hasNext = currentPage < totalPages;

    const handleSearch = (e: React.FormEvent) => {
        e.preventDefault();
        setActiveQuery(searchInput.trim());
        setSkip(0);
    };

    const clearSearch = () => {
        setSearchInput("");
        setActiveQuery("");
        setSkip(0);
    };

    return (
        <div className="space-y-6 max-w-6xl mx-auto">
            <button onClick={() => router.push("/")} className="flex items-center gap-1.5 text-sm font-medium text-slate-400 hover:text-slate-900 transition cursor-pointer w-fit">
                <ArrowLeft size={15} /> Dashboard
            </button>

            {/* Header */}
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
                    <div>
                        <div className="flex items-center gap-2 mb-1">
                            {job.status === "completed"
                                ? <span className="flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-bold text-emerald-700 uppercase tracking-wide"><CheckCircle2 size={12} /> Completed</span>
                                : job.status === "failed"
                                    ? <span className="flex items-center gap-1.5 rounded-full bg-red-50 px-2.5 py-0.5 text-xs font-bold text-red-700 uppercase tracking-wide"><ShieldAlert size={12} /> Failed</span>
                                    : <span className="flex items-center gap-1.5 rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-bold text-amber-700 uppercase tracking-wide"><Loader2 className="animate-spin" size={12} /> Processing</span>}
                        </div>
                        <h1 className="text-xl font-bold text-slate-900">Extraction Report</h1>
                        <div className="flex items-center gap-1.5 mt-1 text-sm text-slate-500">
                            <MapPin size={14} />
                            <span className="tabular-nums">{job.latitude}, {job.longitude}</span>
                            <span className="text-slate-300">·</span>
                            <span>{job.radius_km} km radius</span>
                        </div>
                    </div>
                    <div className="flex gap-4 text-center">
                        <div className="rounded-xl bg-slate-50 border border-slate-100 px-5 py-3">
                            <div className="text-2xl font-bold text-slate-900">{job.result_count ?? "—"}</div>
                            <div className="text-[11px] font-medium text-slate-400 uppercase tracking-wider mt-0.5">Sites Found</div>
                        </div>
                        {job.created_at && (
                            <div className="rounded-xl bg-slate-50 border border-slate-100 px-5 py-3">
                                <div className="text-sm font-semibold text-slate-700">{formatDate(job.created_at)}</div>
                                <div className="text-[11px] font-medium text-slate-400 uppercase tracking-wider mt-0.5">Run Date</div>
                            </div>
                        )}
                    </div>
                </div>
            </div>

            {/* Metrics + Run Metadata */}
            {(metrics || runMeta) && (
                <div className="grid md:grid-cols-2 gap-4">

                    {/* Run Metadata */}
                    {runMeta && (
                        <div className="rounded-2xl border border-slate-200 bg-white shadow-sm overflow-hidden">
                            <div className="px-5 py-3.5 border-b border-slate-100 flex items-center gap-2">
                                <Tag size={15} className="text-indigo-500" />
                                <span className="text-sm font-semibold text-slate-800">Run Metadata</span>
                            </div>
                            <div className="divide-y divide-slate-50">
                                {runMeta.run_id && (
                                    <div className="flex items-center justify-between px-5 py-3">
                                        <div className="flex items-center gap-2 text-xs font-medium text-slate-400">
                                            <Hash size={12} /> Run ID
                                        </div>
                                        <span className="font-mono text-xs text-slate-700 truncate">{runMeta.run_id}</span>
                                    </div>
                                )}
                                {runMeta.created_at && (
                                    <div className="flex items-center justify-between px-5 py-3">
                                        <div className="flex items-center gap-2 text-xs font-medium text-slate-400">
                                            <Calendar size={12} /> Created
                                        </div>
                                        <span className="text-xs text-slate-700 tabular-nums">{formatDate(runMeta.created_at)}</span>
                                    </div>
                                )}
                                {runMeta.scraper_version && (
                                    <div className="flex items-center justify-between px-5 py-3">
                                        <div className="flex items-center gap-2 text-xs font-medium text-slate-400">
                                            <Tag size={12} /> Scraper Version
                                        </div>
                                        <span className="font-mono text-xs text-slate-700">{runMeta.scraper_version}</span>
                                    </div>
                                )}
                                {runMeta.prompt_hash && (
                                    <div className="flex items-center justify-between px-5 py-3">
                                        <div className="flex items-center gap-2 text-xs font-medium text-slate-400">
                                            <Cpu size={12} /> Prompt Hash
                                        </div>
                                        <span className="font-mono text-xs text-slate-500 truncate">{runMeta.prompt_hash}</span>
                                    </div>
                                )}
                            </div>
                        </div>
                    )}

                    {/* Metrics */}
                    {metrics && (
                        <div className="rounded-2xl border border-slate-200 bg-white shadow-sm overflow-hidden">
                            <div className="px-5 py-3.5 border-b border-slate-100 flex items-center gap-2">
                                <Zap size={15} className="text-indigo-500" />
                                <span className="text-sm font-semibold text-slate-800">Metrics</span>
                            </div>
                            <div className="divide-y divide-slate-50">
                                {metrics.total_latency_ms != null && (
                                    <div className="flex items-center justify-between px-5 py-3">
                                        <div className="flex items-center gap-2 text-xs font-medium text-slate-400">
                                            <Clock size={12} /> Latency
                                        </div>
                                        <span className="text-xs font-semibold text-slate-700 tabular-nums">
                                            {metrics.total_latency_ms >= 1000
                                                ? `${(metrics.total_latency_ms / 1000).toFixed(2)} s`
                                                : `${metrics.total_latency_ms} ms`}
                                        </span>
                                    </div>
                                )}
                                {metrics.total_usd_cost != null && (
                                    <div className="flex items-center justify-between px-5 py-3">
                                        <div className="flex items-center gap-2 text-xs font-medium text-slate-400">
                                            <DollarSign size={12} /> Cost
                                        </div>
                                        <span className="text-xs font-semibold text-slate-700 tabular-nums">
                                            ${metrics.total_usd_cost.toFixed(4)}
                                        </span>
                                    </div>
                                )}
                                {metrics.total_tokens_in != null && (
                                    <div className="flex items-center justify-between px-5 py-3">
                                        <div className="flex items-center gap-2 text-xs font-medium text-slate-400">
                                            <Zap size={12} /> Tokens In
                                        </div>
                                        <span className="text-xs font-semibold text-slate-700 tabular-nums">
                                            {metrics.total_tokens_in.toLocaleString()}
                                        </span>
                                    </div>
                                )}
                                {metrics.total_tokens_out != null && (
                                    <div className="flex items-center justify-between px-5 py-3">
                                        <div className="flex items-center gap-2 text-xs font-medium text-slate-400">
                                            <Zap size={12} /> Tokens Out
                                        </div>
                                        <span className="text-xs font-semibold text-slate-700 tabular-nums">
                                            {metrics.total_tokens_out.toLocaleString()}
                                        </span>
                                    </div>
                                )}
                                {metrics.total_model_calls?.length > 0 && (
                                    <div className="px-5 py-3">
                                        <div className="flex items-center gap-2 text-xs font-medium text-slate-400 mb-2">
                                            <Cpu size={12} /> Model Calls
                                        </div>
                                        <div className="space-y-1.5">
                                            {metrics.total_model_calls.map((call: any, i: number) => (
                                                <div key={i} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2">
                                                    <span className="font-mono text-[11px] text-slate-600 truncate">{call.model}</span>
                                                    <span className="text-[11px] text-slate-400 tabular-nums shrink-0 ml-2">
                                                        {call.tokens_in?.toLocaleString()} / {call.tokens_out?.toLocaleString()} tok
                                                    </span>
                                                </div>
                                            ))}
                                        </div>
                                    </div>
                                )}
                            </div>
                        </div>
                    )}
                </div>
            )}

            {/* Results */}
            {job.status === "completed" && (
                <div className="space-y-4">
                    {/* Search + filter bar */}
                    <div className="flex flex-col sm:flex-row gap-3 items-start sm:items-center justify-between">
                        <h2 className="text-base font-semibold text-slate-900">
                            Discovered Sites
                            {job.result_count != null && <span className="ml-2 text-slate-400 font-normal text-sm">({job.result_count})</span>}
                        </h2>
                        <div className="flex flex-wrap gap-2 items-center">
                            <select
                                value={statusFilter}
                                onChange={(e) => { setStatusFilter(e.target.value); setSkip(0); }}
                                className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 focus:ring-2 focus:ring-indigo-100 focus:border-indigo-400 outline-none cursor-pointer"
                            >
                                <option value="">All Statuses</option>
                                <option value="Active">Active</option>
                                <option value="Inactive">Inactive</option>
                                <option value="Unknown">Unknown</option>
                            </select>
                            <form onSubmit={handleSearch} className="flex gap-2">
                                <div className="relative">
                                    <input
                                        type="text"
                                        placeholder="Filter sites…"
                                        value={searchInput}
                                        onChange={(e) => setSearchInput(e.target.value)}
                                        className="rounded-lg border border-slate-200 bg-white pl-3 pr-8 py-2 text-sm text-slate-700 focus:ring-2 focus:ring-indigo-100 focus:border-indigo-400 outline-none w-48"
                                    />
                                    {searchInput && (
                                        <button type="button" onClick={clearSearch} className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700 cursor-pointer">
                                            <X size={14} />
                                        </button>
                                    )}
                                </div>
                                <button type="submit" className="rounded-lg bg-indigo-600 p-2 text-white hover:bg-indigo-700 transition cursor-pointer">
                                    <Search size={16} />
                                </button>
                            </form>
                            {/* Pagination */}
                            <div className="flex items-center gap-1.5">
                                <button
                                    disabled={!hasPrev}
                                    onClick={() => setSkip(skip - limit)}
                                    className={cn("p-1.5 rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 transition", !hasPrev && "opacity-40 cursor-not-allowed pointer-events-none")}
                                >
                                    <ArrowLeft size={14} />
                                </button>
                                <span className="text-xs font-medium text-slate-400 tabular-nums">{currentPage}/{totalPages || 1}</span>
                                <button
                                    disabled={!hasNext}
                                    onClick={() => setSkip(skip + limit)}
                                    className={cn("p-1.5 rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 transition", !hasNext && "opacity-40 cursor-not-allowed pointer-events-none")}
                                >
                                    <ArrowRight size={14} />
                                </button>
                            </div>
                        </div>
                    </div>

                    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                        {!sites && (
                            <div className="col-span-full animate-pulse space-y-3">
                                {[1, 2, 3].map(i => <div key={i} className="h-40 rounded-xl bg-slate-100" />)}
                            </div>
                        )}
                        {sites?.length === 0 && (
                            <div className="col-span-full text-center py-12 text-sm text-slate-400">No sites match the current filters.</div>
                        )}
                        {sites?.map((site: any) => {
                            const name = site.extraction.official_name?.value || "Unnamed Quarry";
                            const nameConf = site.extraction.official_name?.confidence ?? 0;
                            const status = site.extraction.operational_status?.value || "Unknown";
                            const statusConf = site.extraction.operational_status?.confidence ?? 0;
                            const material = site.extraction.materials_produced?.value;
                            const materialConf = site.extraction.materials_produced?.confidence ?? 0;
                            const siteType = site.extraction.site_type?.value;
                            const isVerified = site.extraction.location_verification?.is_verified;

                            return (
                                <div
                                    key={site.site_id}
                                    onClick={() => router.push(`/sites/${site.site_id}`)}
                                    className="cursor-pointer group flex flex-col justify-between overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm transition-all hover:border-indigo-300 hover:shadow-md"
                                >
                                    <div className="p-5 flex-1">
                                        <div className="flex items-start justify-between gap-2 mb-3">
                                            <h3 className="font-semibold leading-snug text-slate-900 line-clamp-2 text-sm">{name}</h3>
                                            <span className={cn(
                                                "shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide",
                                                status === "Active" ? "bg-emerald-100 text-emerald-700" :
                                                    status === "Inactive" ? "bg-slate-100 text-slate-500" : "bg-amber-50 text-amber-600"
                                            )}>
                                                {status}
                                            </span>
                                        </div>
                                        <div className="space-y-2 text-xs text-slate-500">
                                            {siteType && (
                                                <div className="flex items-center gap-1.5">
                                                    <span className="w-1.5 h-1.5 rounded-full bg-indigo-400 shrink-0" />
                                                    <span>{siteType}</span>
                                                </div>
                                            )}
                                            {material && (
                                                <div className="flex items-center gap-1.5">
                                                    <Layers size={12} className="text-indigo-400 shrink-0" />
                                                    <span className="truncate">{material}</span>
                                                    <span className="text-slate-300 ml-auto shrink-0">{Math.round(materialConf * 100)}%</span>
                                                </div>
                                            )}
                                            {isVerified != null && (
                                                <div className="flex items-center gap-1.5">
                                                    <span className={cn("w-1.5 h-1.5 rounded-full shrink-0", isVerified ? "bg-emerald-400" : "bg-slate-300")} />
                                                    <span>{isVerified ? "Location verified" : "Location unverified"}</span>
                                                </div>
                                            )}
                                        </div>
                                    </div>
                                    <div className="border-t border-slate-100 bg-slate-50 px-5 py-3">
                                        <div className="flex items-center justify-between text-[11px] font-medium mb-1.5">
                                            <span className="text-slate-400">Name confidence</span>
                                            <span className={cn(nameConf > 0.7 ? "text-emerald-600" : nameConf > 0.4 ? "text-amber-600" : "text-red-500")}>
                                                {Math.round(nameConf * 100)}%
                                            </span>
                                        </div>
                                        <ConfidenceBar value={nameConf} />
                                    </div>
                                </div>
                            );
                        })}
                    </div>
                </div>
            )}

            {job.status === "failed" && (
                <div className="rounded-2xl border border-red-200 bg-red-50 p-6 text-center text-sm text-red-600">
                    This extraction failed. Please try creating a new job.
                </div>
            )}
        </div>
    );
}