"use client";
import Link from "next/link";
import { AdminAI } from "@/components/admin-ai";
import { AdminPhase07Ai } from "@/components/phase07-admin";
import { ADMIN_NAV, RoleShell, outlineLinkCls } from "@/components/role-shell";

export default function AdminAiPage() {
  return (
    <RoleShell role="ADMIN" title="AI Console" nav={ADMIN_NAV}
      subtitle="AI Teaching Assistant provider, configuration and usage — plus models, datasets and executions.">
      <p>
        <Link href="/admin" className={outlineLinkCls}>
          ← Back to admin dashboard
        </Link>
      </p>
      {/* Phase 07 AI Teaching Assistant controls first. */}
      <AdminPhase07Ai />
      <AdminAI />
    </RoleShell>
  );
}
