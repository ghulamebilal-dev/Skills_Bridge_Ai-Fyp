"use client";
import { use } from "react";
import { VerifyCertificate } from "@/components/phase06-admin";

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return <VerifyCertificate verificationId={decodeURIComponent(id)} />;
}
