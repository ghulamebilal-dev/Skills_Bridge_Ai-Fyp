/** Phase 07: /assistant is now an alias of the student AI Teaching
 * Assistant. Redirect (preserving query params such as assignment_id and
 * course_id) so there is one canonical assistant, not a dead duplicate. */
import { redirect } from "next/navigation";

export default async function AssistantAliasPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (Array.isArray(value)) value.forEach((v) => query.append(key, v));
    else if (value != null) query.set(key, value);
  }
  const suffix = query.toString();
  redirect(`/student/assistant${suffix ? `?${suffix}` : ""}`);
}
