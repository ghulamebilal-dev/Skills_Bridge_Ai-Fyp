"use client";
/** SCR-P07: public QR certificate check (API-066). */
import { use } from "react";
import { useQuery } from "@tanstack/react-query";
import { BadgeCheck, BadgeX } from "lucide-react";
import { verifyCertificate } from "@/lib/api";
import { ErrorState } from "@/components/ui";
import { Skeleton } from "@/components/blueprint";

export default function CertificateVerifyPage(
  { params }: { params: Promise<{ code: string }> }) {
  const { code } = use(params);
  const q = useQuery({ queryKey: ["certificate", code], retry: false,
    queryFn: () => verifyCertificate(code) });
  const d = q.data;
  return (
    <div className="mx-auto max-w-md px-4 py-14">
      <div className="rounded-2xl border border-[#DBEAFE] bg-white p-7 text-center shadow-sm">
        <h1 className="text-2xl font-extrabold text-[#0B1F4B]">Certificate verification</h1>
        <p className="mt-1 text-sm text-[#475569]">Code: <span className="font-mono">{code}</span></p>
        <div className="mt-5">
          {q.isLoading && <Skeleton rows={2} label="Verifying certificate…" />}
          {q.isError && (
            <div className="text-left">
              <BadgeX className="mx-auto h-12 w-12 text-[#DC2626]" aria-hidden />
              <p className="mt-2 text-center font-semibold text-[#0B1F4B]">Not verified</p>
              <div className="mt-3">
                <ErrorState message={(q.error as Error).message}
                  onRetry={() => void q.refetch()} />
              </div>
            </div>)}
          {d && (d.valid === false ? (
            <>
              <BadgeX className="mx-auto h-12 w-12 text-[#DC2626]" aria-hidden />
              <p className="mt-2 font-semibold text-[#0B1F4B]" role="status">
                This certificate is not valid.</p>
              {d.detail && <p className="mt-1 text-sm text-[#475569]">{d.detail}</p>}
            </>
          ) : (
            <>
              <BadgeCheck className="mx-auto h-12 w-12 text-[#16A34A]" aria-hidden />
              <p className="mt-2 font-semibold text-[#0B1F4B]" role="status">
                Valid certificate</p>
              <dl className="mt-4 space-y-2 text-left text-sm">
                {d.holder_name && (
                  <div className="flex justify-between gap-3">
                    <dt className="text-[#475569]">Holder</dt>
                    <dd className="font-semibold text-[#0B1F4B]">{d.holder_name}</dd></div>)}
                {d.event_title && (
                  <div className="flex justify-between gap-3">
                    <dt className="text-[#475569]">Event</dt>
                    <dd className="font-semibold text-[#0B1F4B]">{d.event_title}</dd></div>)}
                {d.issued_at && (
                  <div className="flex justify-between gap-3">
                    <dt className="text-[#475569]">Issued</dt>
                    <dd className="font-semibold text-[#0B1F4B]">
                      {new Date(d.issued_at).toLocaleDateString("en-PK")}</dd></div>)}
              </dl>
            </>
          ))}
        </div>
      </div>
    </div>
  );
}
