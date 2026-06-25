"use client";

import useSWR from "swr";
import { useParams, useRouter } from "next/navigation";
import {
    ArrowLeft, MapPin, Building2, Quote, ExternalLink,
    Activity, Target, CheckCircle, AlertCircle, Hash,
    Calendar, Tag, Cpu, Zap, Clock, DollarSign
} from "lucide-react";
import { cn } from "../../../lib/utils";

const fetcher = (url: string) => fetch(url).then((res) => res.json());

function parseDate(iso: string) {
    const normalized = iso?.replace(/\+00:00Z$/, "Z").replace(/\+00:00$/, "Z");
    const d = new Date(normalized);
    return isNaN(d.getTime()) ? null : d;
}

function formatDate(iso: string) {
    const d = parseDate(iso);
    if (!d) return iso;
    return d.toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

function ConfidenceBar({ value }: { value: number }) {
    return (
        <div className="h-1.5 w-full rounded-full bg-slate-100 overflow-hidden">
            <div
                className={cn("h-full rounded-full transition-all duration-700", value > 0.7 ? "bg-emerald-500" : value > 0.4 ? "bg-amber-400" : "bg-red-400")}
                style={{ width: `${value * 100}%` }}
            />
        </div>
    );
}

function GroundedField({ label, fieldData, icon: Icon, sources }: any) {
    if (!fieldData || fieldData.value === null) return null;
    const conf = fieldData.confidence ?? 0;

    return (
        <div className="rounded-xl border border-slate-200 bg-white overflow-hidden shadow-sm">
            <div className="px-4 pt-4 pb-3">
                <div className="flex items-center gap-2 mb-2">
                    <Icon size={14} className="text-slate-400" />
                    <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">{label}</span>
                </div>
                <div className="text-base font-semibold text-slate-900">{fieldData.value}</div>
            </div>

            <div className="border-t border-slate-100 bg-slate-50 px-4 py-3 space-y-2">
                {fieldData.evidence?.length > 0 ? (
                    fieldData.evidence.map((ev: any, idx: number) => {
                        const source = sources?.find((s: any) => s.source_id === ev.source_id);
                        return (
                            <div key={idx} className="text-xs text-slate-500">
                                <div className="flex items-start gap-1.5 mb-1">
                                    <Quote size={11} className="mt-0.5 shrink-0 text-indigo-300" />
                                    <span className="italic text-slate-600 line-clamp-2">"{ev.quote}"</span>
                                </div>
                                {source && (
                                    <span className="text-slate-400 capitalize">{source.trust_tier}</span>
                                )}
                            </div>
                        );
                    })
                ) : (
                    <span className="text-xs text-slate-400">{fieldData.abstain_reason || "No evidence"}</span>
                )}

                <div className="flex justify-end pt-1.5 border-t border-slate-100 mt-1">
                    <span className={cn("text-xs font-semibold", conf > 0.7 ? "text-emerald-600" : conf > 0.4 ? "text-amber-500" : "text-slate-400")}>
                        {Math.round(conf * 100)}% conf
                    </span>
                </div>
            </div>
        </div>
    );
}

function GroundedListField({ label, items, icon: Icon, sources }: { label: string; items: any[]; icon: any; sources: any[] }) {
    if (!items?.length) return null;

    return (
        <div className="rounded-xl border border-slate-200 bg-white overflow-hidden shadow-sm">
            <div className="px-4 pt-4 pb-3">
                <div className="flex items-center gap-2 mb-3">
                    <Icon size={14} className="text-slate-400" />
                    <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">{label}</span>
                </div>
                <div className="space-y-3">
                    {items.map((fieldData: any, idx: number) => {
                        const conf = fieldData.confidence ?? 0;
                        return (
                            <div key={idx} className="rounded-lg border border-slate-100 bg-slate-50 p-3">
                                <div className="flex items-center justify-between gap-2 mb-2">
                                    <span className="text-sm font-semibold text-slate-800">{fieldData.value}</span>
                                    <span className={cn("text-xs font-semibold shrink-0", conf > 0.7 ? "text-emerald-600" : conf > 0.4 ? "text-amber-500" : "text-slate-400")}>
                                        {Math.round(conf * 100)}%
                                    </span>
                                </div>
                                <ConfidenceBar value={conf} />
                                {fieldData.evidence?.length > 0 && (
                                    <div className="mt-2 space-y-1.5">
                                        {fieldData.evidence.map((ev: any, eIdx: number) => {
                                            const source = sources?.find((s: any) => s.source_id === ev.source_id);
                                            return (
                                                <div key={eIdx} className="text-xs text-slate-500">
                                                    <div className="flex items-start gap-1.5">
                                                        <Quote size={11} className="mt-0.5 shrink-0 text-indigo-300" />
                                                        <span className="italic text-slate-600 line-clamp-2">"{ev.quote}"</span>
                                                    </div>
                                                    {source && (
                                                        <span className="text-slate-400 capitalize ml-5">{source.trust_tier}</span>
                                                    )}
                                                </div>
                                            );
                                        })}
                                    </div>
                                )}
                            </div>
                        );
                    })}
                </div>
            </div>
        </div>
    );
}

export default function SiteDetail() {
    const params = useParams();
    const router = useRouter();
    const { data: site, error } = useSWR(`/api/sites/${params.site_id}`, fetcher);

    if (error) return <div className="py-20 text-center text-sm text-red-500">Failed to load site data.</div>;
    if (!site) return <div className="py-20 text-center text-sm text-slate-400 animate-pulse">Loading site details…</div>;

    const ext = site.extraction;
    const sources = site.provenance?.sources ?? [];
    const meta = site.run_metadata;
    const metrics = site.metrics;
    const locVer = ext.location_verification;

    return (
        <div className="space-y-6 max-w-5xl mx-auto">
            <button onClick={() => router.back()} className="flex items-center gap-1.5 text-sm font-medium text-slate-400 hover:text-slate-900 transition cursor-pointer w-fit">
                <ArrowLeft size={15} /> Back
            </button>

            {/* Hero header */}
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-4">
                    <div className="flex-1 min-w-0">
                        <div className="flex flex-wrap gap-2 mb-3">
                            <span className={cn(
                                "rounded-full px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider",
                                ext.operational_status?.value === "Active" ? "bg-emerald-100 text-emerald-700" :
                                    ext.operational_status?.value === "Inactive" ? "bg-slate-100 text-slate-500" : "bg-amber-50 text-amber-600"
                            )}>
                                {ext.operational_status?.value || "Unknown Status"}
                            </span>
                            {ext.site_type?.value && (
                                <span className="rounded-full px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider bg-indigo-100 text-indigo-700">
                                    {ext.site_type.value}
                                </span>
                            )}
                            {locVer?.is_verified != null && (
                                <span className={cn("rounded-full px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider flex items-center gap-1", locVer.is_verified ? "bg-emerald-50 text-emerald-600" : "bg-slate-100 text-slate-500")}>
                                    {locVer.is_verified ? <CheckCircle size={10} /> : <AlertCircle size={10} />}
                                    {locVer.is_verified ? "Verified" : "Unverified"}
                                </span>
                            )}
                        </div>
                        <h1 className="text-2xl font-bold text-slate-900 leading-tight">{ext.official_name?.value || "Unnamed Record"}</h1>
                        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 mt-2 text-sm text-slate-500">
                            <span className="flex items-center gap-1.5">
                                <MapPin size={14} className="text-slate-400" />
                                <span className="tabular-nums">{site.input?.latitude}, {site.input?.longitude}</span>
                            </span>
                            {site.input?.radius_km && (
                                <span className="text-slate-300">·</span>
                            )}
                            {site.input?.radius_km && (
                                <span>{site.input.radius_km} km search radius</span>
                            )}
                        </div>
                    </div>

                    {/* Confidence stat */}
                    {ext.official_name?.confidence != null && (
                        <div className="rounded-xl bg-slate-50 border border-slate-100 px-5 py-4 text-center shrink-0">
                            <div className={cn("text-3xl font-bold tabular-nums", ext.official_name.confidence > 0.7 ? "text-emerald-600" : ext.official_name.confidence > 0.4 ? "text-amber-500" : "text-red-500")}>
                                {Math.round(ext.official_name.confidence * 100)}%
                            </div>
                            <div className="text-[11px] font-medium text-slate-400 uppercase tracking-wider mt-0.5">Name Confidence</div>
                            <div className="mt-2 w-24"><ConfidenceBar value={ext.official_name.confidence} /></div>
                        </div>
                    )}
                </div>
            </div>

            {/* Top Stat Strips (Metadata & Metrics) */}
            <div className="space-y-3">
                {/* Metadata strip */}
                {(meta || locVer) && (
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                        {meta?.run_id && (
                            <button
                                onClick={() => router.push(`/jobs/${meta.run_id}`)}
                                className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm text-left hover:border-indigo-300 hover:shadow-md transition-all cursor-pointer group"
                            >
                                <div className="flex items-center justify-between gap-1.5 text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                                    <span className="flex items-center gap-1.5"><Hash size={11} /> Run ID</span>
                                    <ExternalLink size={11} className="text-indigo-400 opacity-0 group-hover:opacity-100 transition" />
                                </div>
                                <div className="text-xs font-mono text-indigo-600 group-hover:text-indigo-800 truncate transition">{meta.run_id}</div>
                            </button>
                        )}
                        {meta?.created_at && (
                            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                                <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                                    <Calendar size={11} /> Created
                                </div>
                                <div className="text-xs text-slate-700">{formatDate(meta.created_at)}</div>
                            </div>
                        )}
                        {meta?.scraper_version && (
                            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                                <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                                    <Tag size={11} /> Version
                                </div>
                                <div className="text-xs font-mono text-slate-700">{meta.scraper_version}</div>
                            </div>
                        )}
                        {locVer?.method && (
                            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                                <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                                    <Cpu size={11} /> Verification
                                </div>
                                <div className="text-xs text-slate-700">{locVer.method}</div>
                                {locVer.extracted_city && <div className="text-xs text-slate-400 mt-0.5">{locVer.extracted_city}</div>}
                            </div>
                        )}
                    </div>
                )}

                {/* Metrics strip */}
                {metrics && (
                    <div className="space-y-3">
                        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                            {metrics.latency_ms != null && (
                                <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                                    <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                                        <Clock size={11} /> Latency
                                    </div>
                                    <div className="text-xs font-semibold text-slate-700 tabular-nums">
                                        {metrics.latency_ms >= 1000 ? `${(metrics.latency_ms / 1000).toFixed(2)} s` : `${metrics.latency_ms} ms`}
                                    </div>
                                </div>
                            )}
                            {metrics.usd_cost != null && (
                                <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                                    <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                                        <DollarSign size={11} /> Cost
                                    </div>
                                    <div className="text-xs font-semibold text-slate-700 tabular-nums">
                                        ${metrics.usd_cost.toFixed(4)}
                                    </div>
                                </div>
                            )}
                            {metrics.llm_tokens_in != null && (
                                <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                                    <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                                        <Zap size={11} /> Tokens In
                                    </div>
                                    <div className="text-xs font-semibold text-slate-700 tabular-nums">
                                        {metrics.llm_tokens_in.toLocaleString()}
                                    </div>
                                </div>
                            )}
                            {metrics.llm_tokens_out != null && (
                                <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                                    <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                                        <Zap size={11} /> Tokens Out
                                    </div>
                                    <div className="text-xs font-semibold text-slate-700 tabular-nums">
                                        {metrics.llm_tokens_out.toLocaleString()}
                                    </div>
                                </div>
                            )}
                        </div>

                        {/* Detailed Model Calls Grid */}
                        {metrics.model_calls?.length > 0 && (
                            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                                <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-3">
                                    <Cpu size={11} /> Model Calls Breakdown
                                </div>
                                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                                    {metrics.model_calls.map((call: any, i: number) => (
                                        <div key={i} className="flex flex-col justify-between rounded-xl bg-slate-50 border border-slate-100 p-3.5">
                                            <div className="flex items-start justify-between gap-2 mb-2">
                                                <span className="font-mono text-xs font-semibold text-slate-700 truncate">{call.model}</span>
                                                {call.purpose && (
                                                    <span className="rounded px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider bg-indigo-50 text-indigo-600 border border-indigo-100/60 shrink-0">
                                                        {call.purpose}
                                                    </span>
                                                )}
                                            </div>
                                            <div className="flex items-center justify-between text-[11px] text-slate-400 tabular-nums">
                                                <span>{call.tokens_in?.toLocaleString()} in / {call.tokens_out?.toLocaleString()} out</span>
                                                {call.usd_cost != null && (
                                                    <span className={cn("font-medium", call.usd_cost > 0 ? "text-slate-600" : "text-slate-400")}>
                                                        {`$${call.usd_cost.toFixed(5)}`}
                                                    </span>
                                                )}
                                            </div>
                                        </div>
                                    ))}
                                </div>
                            </div>
                        )}
                    </div>
                )}
            </div>

            {/* Extraction fields */}
            <div>
                <h2 className="text-sm font-semibold text-slate-700 mb-3 flex items-center gap-2">
                    <Activity size={15} className="text-indigo-500" /> Extracted Data
                </h2>
                <div className="grid md:grid-cols-2 gap-4">
                    <GroundedField label="Official Name" fieldData={ext.official_name} icon={Tag} sources={sources} />
                    <GroundedField label="Operational Status" fieldData={ext.operational_status} icon={Activity} sources={sources} />
                    {ext.materials_produced?.length > 0 && (
                        <GroundedListField label="Materials Produced" items={ext.materials_produced} icon={Building2} sources={sources} />
                    )}
                    <GroundedField label="Site Type" fieldData={ext.site_type} icon={MapPin} sources={sources} />
                    <GroundedField label="Description" fieldData={ext.description} icon={Activity} sources={sources} />
                    {ext.certifications?.length > 0 && (
                        <GroundedListField label="Certifications" items={ext.certifications} icon={CheckCircle} sources={sources} />
                    )}
                </div>
            </div>

            {/* Sources table */}
            {sources.length > 0 && (
                <div className="rounded-2xl border border-slate-200 bg-white overflow-hidden shadow-sm">
                    <div className="px-5 py-3.5 border-b border-slate-100 flex items-center gap-2">
                        <Target size={16} className="text-indigo-500" />
                        <span className="font-semibold text-slate-800 text-sm">Data Provenance</span>
                        <span className="ml-auto text-xs text-slate-400">{sources.length} source{sources.length !== 1 ? "s" : ""}</span>
                    </div>
                    <div className="overflow-x-auto">
                        <table className="w-full text-left text-sm">
                            <thead className="border-b border-slate-100">
                                <tr>
                                    {["Source ID", "Trust Tier", "Fetched At", "URL"].map(h => (
                                        <th key={h} className="px-5 py-3 text-[11px] font-semibold text-slate-400 uppercase tracking-wider">{h}</th>
                                    ))}
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-50">
                                {sources.map((src: any) => (
                                    <tr key={src.source_id} className="hover:bg-slate-50 transition">
                                        <td className="px-5 py-3.5 font-mono text-xs text-slate-600">{src.source_id}</td>
                                        <td className="px-5 py-3.5">
                                            <span className="rounded-full px-2 py-0.5 text-[11px] font-semibold capitalize bg-indigo-50 text-indigo-700">{src.trust_tier}</span>
                                        </td>
                                        <td className="px-5 py-3.5 text-xs text-slate-500 tabular-nums whitespace-nowrap">{formatDate(src.fetched_at)}</td>
                                        <td className="px-5 py-3.5">
                                            <a href={src.url} target="_blank" rel="noreferrer" className="flex items-center gap-1 text-xs text-indigo-600 hover:underline cursor-pointer">
                                                View <ExternalLink size={12} />
                                            </a>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </div>
            )}

            {/* Schema version */}
            {site.schema_version && (
                <p className="text-[11px] text-slate-300 text-right">Schema v{site.schema_version}</p>
            )}
        </div>
    );
}