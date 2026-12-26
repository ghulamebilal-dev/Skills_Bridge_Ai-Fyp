"use client";
import { use, useEffect, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, API_URL, getToken } from "@/lib/api";
import { RequireRole, useAuth } from "@/lib/auth";
import { Button, ErrorState, Spinner, StatusBadge } from "@/components/ui";

interface SessionDetail { id: string; title: string; status: string;
  host_user_id: string;
  participants: { user_id: string; full_name: string | null; attended: boolean }[] }
interface JoinResult { session: SessionDetail;
  webrtc: { ice_servers: RTCIceServer[]; turn_configured: boolean;
            sfu_configured: boolean; mode: string; limitation: string | null };
  signaling_url: string }

function Inner({ id }: { id: string }) {
  const { user } = useAuth();
  const localVideo = useRef<HTMLVideoElement>(null);
  const remoteVideo = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const pcRef = useRef<RTCPeerConnection | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const [joined, setJoined] = useState<JoinResult | null>(null);
  const [micOn, setMicOn] = useState(true);
  const [camOn, setCamOn] = useState(true);
  const [status, setStatus] = useState<string>("Not joined yet.");
  const [chat, setChat] = useState<{ from: string; text: string }[]>([]);
  const [chatText, setChatText] = useState("");
  const detail = useQuery({ queryKey: ["classroom", id],
    queryFn: () => api<SessionDetail>(`/classroom/sessions/${id}`) });

  const cleanup = () => {
    wsRef.current?.close();
    pcRef.current?.close();
    streamRef.current?.getTracks().forEach((t) => t.stop());
    wsRef.current = null; pcRef.current = null; streamRef.current = null;
  };
  useEffect(() => cleanup, []);

  const join = useMutation({
    mutationFn: () => api<JoinResult>(`/classroom/sessions/${id}/join`, { method: "POST" }),
    onSuccess: async (data) => {
      setJoined(data);
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
        streamRef.current = stream;
        if (localVideo.current) localVideo.current.srcObject = stream;
        setStatus("Camera and microphone ready. Connecting signaling…");
      } catch {
        setStatus("Camera/microphone permission was denied or unavailable. "
          + "You can still join signaling and chat, but others will not see or hear you.");
      }
      const wsBase = API_URL.replace(/^http/, "ws").replace(/\/api\/v1$/, "");
      const ws = new WebSocket(
        `${wsBase}/api/v1/classroom/ws/${id}?token=${encodeURIComponent(getToken() ?? "")}`);
      wsRef.current = ws;
      const makePeer = (peerId: string, initiator: boolean) => {
        const pc = new RTCPeerConnection({ iceServers: data.webrtc.ice_servers });
        pcRef.current = pc;
        streamRef.current?.getTracks().forEach((t) => pc.addTrack(t, streamRef.current!));
        pc.ontrack = (event) => {
          if (remoteVideo.current) remoteVideo.current.srcObject = event.streams[0];
          setStatus("Connected — remote video received.");
        };
        pc.onicecandidate = (event) => {
          if (event.candidate) ws.send(JSON.stringify(
            { type: "ice-candidate", to: peerId, candidate: event.candidate }));
        };
        pc.onconnectionstatechange = () =>
          setStatus(`Peer connection: ${pc.connectionState}`);
        if (initiator) {
          void pc.createOffer().then(async (offer) => {
            await pc.setLocalDescription(offer);
            ws.send(JSON.stringify({ type: "offer", to: peerId, sdp: offer }));
          });
        }
        return pc;
      };
      ws.onmessage = async (event) => {
        const message = JSON.parse(event.data as string) as {
          type: string; user_id?: string; from?: string; peers?: string[];
          sdp?: RTCSessionDescriptionInit; candidate?: RTCIceCandidateInit; text?: string };
        if (message.type === "joined") {
          setStatus(message.peers?.length
            ? "Signaling connected. Calling the other participant…"
            : "Signaling connected. Waiting for the other participant to join…");
          if (message.peers?.length) makePeer(message.peers[0], true);
        } else if (message.type === "peer-joined" && message.user_id) {
          setStatus("Another participant joined.");
        } else if (message.type === "offer" && message.from && message.sdp) {
          const pc = makePeer(message.from, false);
          await pc.setRemoteDescription(message.sdp);
          const answer = await pc.createAnswer();
          await pc.setLocalDescription(answer);
          ws.send(JSON.stringify({ type: "answer", to: message.from, sdp: answer }));
        } else if (message.type === "answer" && message.sdp) {
          await pcRef.current?.setRemoteDescription(message.sdp);
        } else if (message.type === "ice-candidate" && message.candidate) {
          await pcRef.current?.addIceCandidate(message.candidate).catch(() => undefined);
        } else if (message.type === "chat" && message.text) {
          setChat((c) => [...c, { from: message.from ?? "peer", text: message.text! }]);
        } else if (message.type === "peer-left") {
          setStatus("The other participant left.");
        }
      };
      ws.onerror = () => setStatus("Signaling connection failed.");
    },
    onError: (e) => setStatus((e as Error).message),
  });

  const leave = useMutation({
    mutationFn: () => api(`/classroom/sessions/${id}/leave`, { method: "POST" }),
    onSuccess: () => { cleanup(); setJoined(null); setStatus("You left the session."); },
  });
  const end = useMutation({
    mutationFn: () => api(`/classroom/sessions/${id}/end`, { method: "POST" }),
    onSuccess: () => { cleanup(); setJoined(null); setStatus("Session ended by host."); },
  });

  if (detail.isLoading) return <div className="mx-auto max-w-4xl px-4 py-10"><Spinner /></div>;
  if (detail.isError || !detail.data) return (
    <div className="mx-auto max-w-4xl px-4 py-10">
      <ErrorState message={(detail.error as Error)?.message ?? "Session not found"} /></div>);
  const s = detail.data;

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-3xl font-extrabold text-[#0A2540]">{s.title}</h1>
        <StatusBadge status={joined?.session.status ?? s.status} />
      </div>
      <p className="mt-1 text-sm text-[#5B7290]">Participants: {
        s.participants.map((p) => `${p.full_name}${p.attended ? " (attended)" : ""}`).join(", ")}</p>
      {joined?.webrtc.limitation && (
        <p className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900" role="note">
          {joined.webrtc.limitation}</p>)}
      <p className="mt-3 text-sm font-medium text-[#0A2540]" role="status">{status}</p>

      <div className="mt-6 grid gap-4 sm:grid-cols-2">
        <figure className="overflow-hidden rounded-2xl bg-[#0F2A44]">
          <video ref={localVideo} autoPlay muted playsInline
            className="aspect-video w-full object-cover" aria-label="Your camera preview" />
          <figcaption className="p-2 text-sm text-white">You</figcaption>
        </figure>
        <figure className="overflow-hidden rounded-2xl bg-[#0F2A44]">
          <video ref={remoteVideo} autoPlay playsInline
            className="aspect-video w-full object-cover" aria-label="Remote participant video" />
          <figcaption className="p-2 text-sm text-white">Other participant</figcaption>
        </figure>
      </div>

      <div className="mt-5 flex flex-wrap gap-2">
        {!joined && <Button onClick={() => join.mutate()} disabled={join.isPending}>
          Join with camera & microphone</Button>}
        {joined && <>
          <Button variant="outline" onClick={() => {
            const next = !micOn; setMicOn(next);
            streamRef.current?.getAudioTracks().forEach((t) => { t.enabled = next; });
          }}>{micOn ? "Mute microphone" : "Unmute microphone"}</Button>
          <Button variant="outline" onClick={() => {
            const next = !camOn; setCamOn(next);
            streamRef.current?.getVideoTracks().forEach((t) => { t.enabled = next; });
          }}>{camOn ? "Turn camera off" : "Turn camera on"}</Button>
          <Button variant="danger" onClick={() => leave.mutate()}>Leave</Button>
          {user?.id === s.host_user_id && (
            <Button variant="danger" onClick={() => end.mutate()}>End session for everyone</Button>)}
        </>}
      </div>

      {joined && (
        <section className="mt-8 rounded-2xl border border-[#DCE8F7] bg-white p-5" aria-labelledby="chat-h">
          <h2 id="chat-h" className="font-bold text-[#0A2540]">Session chat</h2>
          <ul className="mt-3 space-y-1 text-sm">
            {chat.map((m, i) => <li key={i}><strong>{m.from === user?.id ? "You" : "Peer"}:</strong> {m.text}</li>)}
            {chat.length === 0 && <li className="text-[#5B7290]">No messages yet.</li>}
          </ul>
          <form className="mt-3 flex gap-2" onSubmit={(e) => {
            e.preventDefault();
            if (!chatText.trim()) return;
            wsRef.current?.send(JSON.stringify({ type: "chat", text: chatText.trim() }));
            setChat((c) => [...c, { from: user?.id ?? "you", text: chatText.trim() }]);
            setChatText("");
          }}>
            <input value={chatText} onChange={(e) => setChatText(e.target.value)}
              className="w-full rounded-lg border border-[#DCE8F7] px-3 py-2 text-sm"
              placeholder="Message the session" aria-label="Chat message" />
            <Button type="submit">Send</Button>
          </form>
        </section>)}
    </div>
  );
}

export default function ClassroomSessionPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return <RequireRole roles={["STUDENT", "TEACHER", "PSYCHOLOGIST", "ADMIN"]}>
    <Inner id={id} /></RequireRole>;
}
