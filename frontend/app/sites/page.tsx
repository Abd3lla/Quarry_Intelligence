"use client";

import { useState } from "react";
import useSWR from "swr";
import { useRouter } from "next/navigation";
import { Search, ArrowLeft, ArrowRight, Layers, MapPin, X, CheckCircle, AlertCircle } from "lucide-react";
import { cn } from "../../lib/utils";

const fetcher = (url: string) => fetch(url).then((res) => res.json());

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

export default function GlobalSites() {
    const router = useRouter();
    const [searchInput, setSearchInput] = useState("");
    const [activeQuery, setActiveQuery] = useState("");
    const [statusFilter, setStatusFilter] = useState("");
    const [jobIdInput, setJobIdInput] = useState("");
    const [activeJobId, setActiveJobId] = useState("");
    const [skip, setSkip] = useState(0);
    const limit = 50;

    let queryUrl = `/api/sites?skip=${skip}&limit=${limit}`;
    if (activeQuery) queryUrl += `&q=${encodeURIComponent(activeQuery)}`;
    if (statusFilter) queryUrl += `&status=${encodeURIComponent(statusFilter)}`;
    if (activeJobId) queryUrl += `&job_id=${encodeURIComponent(activeJobId)}`;

    const { data: sites, isLoading } = useSWR(queryUrl, fetcher);

    const handleSearch = (e: React.FormEvent) => {
        e.preventDefault();
        if (searchInput && searchInput.trim().length < 2) return;
        setActiveQuery(searchInput.trim());
        setActiveJobId(jobIdInput.trim());
        setSkip(0);
    };

    const clearAll = () => {
        setSearchInput(""); setActiveQuery("");
        setJobIdInput(""); setActiveJobId("");
        setStatusFilter("");
        setSkip(0);
    };

    const hasFilters = activeQuery || activeJobId || statusFilter;
    const hasPrev = skip > 0;
    const hasNext = (sites?.length ?? 0) >= limit;

    return (
        <div className="space-y-6">
            {/* Header + Filters */}
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
                    <div>
                        <h1 className="text-xl font-bold text-slate-900">Global Directory</h1>
                        <p className="text-sm text-slate-400 mt-0.5">Search and filter all discovered quarry sites.</p>
                    </div>

                    <form onSubmit={handleSearch} className="flex flex-wrap gap-2 items-end">
                        <div className="flex flex-col gap-1">
                            <label className="text-[11px] font-medium text-slate-400 uppercase tracking-wide">Status</label>
                            <select
                                value={statusFilter}
                                onChange={(e) => { setStatusFilter(e.target.value); setSkip(0); }}
                                className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700 focus:ring-2 focus:ring-indigo-100 focus:border-indigo-400 outline-none cursor-pointer"
                            >
                                <option value="">All</option>
                                <option value="Active">Active</option>
                                <option value="Inactive">Inactive</option>
                                <option value="Unknown">Unknown</option>
                            </select>
                        </div>
                        <div className="flex flex-col gap-1">
                            <label className="text-[11px] font-medium text-slate-400 uppercase tracking-wide">Job ID</label>
                            <input
                                type="text"
                                placeholder="Filter by job…"
                                value={jobIdInput}
                                onChange={(e) => setJobIdInput(e.target.value)}
                                className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700 focus:ring-2 focus:ring-indigo-100 focus:border-indigo-400 outline-none w-44"
                            />
                        </div>
                        <div className="flex flex-col gap-1">
                            <label className="text-[11px] font-medium text-slate-400 uppercase tracking-wide">Search</label>
                            <div className="flex gap-2">
                                <input
                                    type="text"
                                    placeholder="Site name…"
                                    value={searchInput}
                                    onChange={(e) => setSearchInput(e.target.value)}
                                    className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700 focus:ring-2 focus:ring-indigo-100 focus:border-indigo-400 outline-none w-44"
                                />
                                <button type="submit" className="rounded-lg bg-indigo-600 px-3 py-2 text-white hover:bg-indigo-700 transition cursor-pointer">
                                    <Search size={16} />
                                </button>
                                {hasFilters && (
                                    <button type="button" onClick={clearAll} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-slate-500 hover:bg-slate-50 transition cursor-pointer">
                                        <X size={16} />
                                    </button>
                                )}
                            </div>
                        </div>
                    </form>
                </div>
            </div>

            {/* Active filter chips */}
            {hasFilters && (
                <div className="flex flex-wrap gap-2">
                    {activeQuery && (
                        <span className="flex items-center gap-1.5 rounded-full bg-indigo-50 border border-indigo-100 px-3 py-1 text-xs font-medium text-indigo-700">
                            Name: "{activeQuery}" <button onClick={() => { setActiveQuery(""); setSearchInput(""); }} className="cursor-pointer hover:text-indigo-900"><X size={11} /></button>
                        </span>
                    )}
                    {activeJobId && (
                        <span className="flex items-center gap-1.5 rounded-full bg-indigo-50 border border-indigo-100 px-3 py-1 text-xs font-medium text-indigo-700">
                            Job: {activeJobId.slice(0, 12)}… <button onClick={() => { setActiveJobId(""); setJobIdInput(""); }} className="cursor-pointer hover:text-indigo-900"><X size={11} /></button>
                        </span>
                    )}
                    {statusFilter && (
                        <span className="flex items-center gap-1.5 rounded-full bg-indigo-50 border border-indigo-100 px-3 py-1 text-xs font-medium text-indigo-700">
                            Status: {statusFilter} <button onClick={() => setStatusFilter("")} className="cursor-pointer hover:text-indigo-900"><X size={11} /></button>
                        </span>
                    )}
                </div>
            )}

            {/* Grid */}
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                {isLoading && (
                    <div className="col-span-full animate-pulse space-y-3">
                        {[1, 2, 3, 4, 5, 6].map(i => <div key={i} className="h-44 rounded-xl bg-slate-100" />)}
                    </div>
                )}
                {!isLoading && sites?.length === 0 && (
                    <div className="col-span-full flex flex-col items-center justify-center py-16 text-slate-400">
                        <AlertCircle size={28} className="mb-2 opacity-40" />
                        <p className="text-sm">No sites match your filters.</p>
                    </div>
                )}

                {sites?.map((site: any) => {
                    const name = site.extraction.official_name?.value || "Unnamed Quarry";
                    const nameConf = site.extraction.official_name?.confidence ?? 0;
                    const status = site.extraction.operational_status?.value || "Unknown";
                    const material = site.extraction.materials_produced?.value;
                    const materialConf = site.extraction.materials_produced?.confidence ?? 0;
                    const siteType = site.extraction.site_type?.value;
                    const isVerified = site.extraction.location_verification?.is_verified;
                    const coords = site.input;

                    return (
                        <div
                            key={site.site_id}
                            onClick={() => router.push(`/sites/${site.site_id}`)}
                            className="cursor-pointer group flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm hover:border-indigo-300 hover:shadow-md transition-all"
                        >
                            <div className="p-5 flex-1">
                                <div className="flex items-start justify-between gap-2 mb-3">
                                    <h3 className="font-semibold text-sm text-slate-900 line-clamp-2 leading-snug">{name}</h3>
                                    <span className={cn(
                                        "shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide",
                                        status === "Active" ? "bg-emerald-100 text-emerald-700" :
                                            status === "Inactive" ? "bg-slate-100 text-slate-500" : "bg-amber-50 text-amber-600"
                                    )}>
                                        {status}
                                    </span>
                                </div>

                                <div className="space-y-1.5 text-xs text-slate-500">
                                    <div className="flex items-center gap-1.5">
                                        <MapPin size={12} className="text-slate-300 shrink-0" />
                                        <span className="tabular-nums">{coords.latitude}, {coords.longitude}</span>
                                        <span className="text-slate-200 mx-1">·</span>
                                        <span>{coords.radius_km} km</span>
                                    </div>
                                    {siteType && (
                                        <div className="flex items-center gap-1.5">
                                            <span className="w-1.5 h-1.5 rounded-full bg-indigo-300 shrink-0" />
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
                                            {isVerified
                                                ? <CheckCircle size={12} className="text-emerald-400 shrink-0" />
                                                : <AlertCircle size={12} className="text-slate-300 shrink-0" />}
                                            <span>{isVerified ? "Location verified" : "Unverified"}</span>
                                        </div>
                                    )}
                                </div>
                            </div>

                            <div className="border-t border-slate-100 bg-slate-50 px-5 py-3">
                                <div className="flex items-center justify-between text-[11px] font-medium mb-1.5">
                                    <span className="text-slate-400">Name confidence</span>
                                    <span className={cn(nameConf > 0.7 ? "text-emerald-600" : nameConf > 0.4 ? "text-amber-500" : "text-red-500")}>
                                        {Math.round(nameConf * 100)}%
                                    </span>
                                </div>
                                <ConfidenceBar value={nameConf} />
                            </div>
                        </div>
                    );
                })}
            </div>

            {/* Pagination */}
            <div className="flex items-center justify-between border-t border-slate-100 pt-4">
                <button
                    disabled={!hasPrev}
                    onClick={() => setSkip(skip - limit)}
                    className={cn(
                        "flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-50 transition",
                        !hasPrev && "opacity-40 cursor-not-allowed pointer-events-none"
                    )}
                >
                    <ArrowLeft size={15} /> Previous
                </button>
                <span className="text-xs text-slate-400">
                    Showing {skip + 1}–{skip + (sites?.length || 0)}
                </span>
                <button
                    disabled={!hasNext}
                    onClick={() => setSkip(skip + limit)}
                    className={cn(
                        "flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-50 transition",
                        !hasNext && "opacity-40 cursor-not-allowed pointer-events-none"
                    )}
                >
                    Next <ArrowRight size={15} />
                </button>
            </div>
        </div>
    );
}