/** Legacy Phase 2 rewards page (student-only duplicate). Phase 05 moved
 * rewards to /student/rewards. */
import { redirect } from "next/navigation";

export default function LegacyRewardsPage() {
  redirect("/student/rewards");
}
