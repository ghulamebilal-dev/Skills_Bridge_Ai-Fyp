/** Legacy Phase 2 gamification page (student-only duplicate of the old
 * /gamification/me view). Phase 05 moved this to /student/achievements. */
import { redirect } from "next/navigation";

export default function LegacyGamificationPage() {
  redirect("/student/achievements");
}
