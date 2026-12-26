/** Blueprint Section 4.3 route; maps [sessionId] onto the existing classroom page. */
import ClassroomSessionPage from "../../../classroom/[id]/page";
export default async function Page({ params }: { params: Promise<{ sessionId: string }> }) {
  const { sessionId } = await params;
  return <ClassroomSessionPage params={Promise.resolve({ id: sessionId })} />;
}
