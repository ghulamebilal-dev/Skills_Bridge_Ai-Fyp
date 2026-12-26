/** Phase 07 alias: the admin AI console (including the Phase 07 Teaching
 * Assistant section) lives at /admin/ai. */
import { redirect } from "next/navigation";

export default function AdminAiAssistantAliasPage() {
  redirect("/admin/ai");
}
