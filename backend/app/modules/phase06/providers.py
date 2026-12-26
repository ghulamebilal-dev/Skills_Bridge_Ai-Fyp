"""Live-class meeting provider adapter.

Two providers:
- external_link: teacher pastes a validated Zoom/Meet/Teams URL. Host and
  participant links are separate fields; the host link is never serialized
  for students.
- env_api: an API-backed provider (Zoom/Meet/Teams) configured by env
  (LIVE_MEETING_PROVIDER / LIVE_MEETING_API_BASE_URL / LIVE_MEETING_API_KEY).
  This build ships the adapter boundary + honest status reporting only:
  with credentials absent it reports not_configured and meeting creation is
  refused. No fake meeting links are ever generated. Wiring a real vendor
  API means implementing EnvApiProvider.create_meeting against that
  vendor's documented API with the operator's own credentials.
"""
from dataclasses import dataclass
from typing import Protocol

from fastapi import HTTPException

from app.core.config import get_settings
from app.modules.phase06.common import validate_meeting_url


@dataclass
class MeetingLinks:
    participant_url: str | None
    host_url: str | None
    provider_meeting_id: str | None = None
    provider_status: str | None = None


class MeetingProvider(Protocol):
    name: str

    def status(self) -> dict: ...
    def create_meeting(self, *, title: str, participant_url: str | None,
                       host_url: str | None) -> MeetingLinks: ...
    def cancel_meeting(self, provider_meeting_id: str | None) -> str: ...


class ExternalLinkProvider:
    name = "external_link"

    def status(self) -> dict:
        return {"provider": self.name, "configured": True, "status": "ready",
                "detail": "Teacher pastes a validated Zoom/Google Meet/"
                          "Microsoft Teams link; no vendor API is called."}

    def create_meeting(self, *, title, participant_url, host_url):
        if not participant_url:
            raise HTTPException(
                400, "participant_url is required for external_link live classes")
        participant = validate_meeting_url(participant_url, "participant_url")
        host = validate_meeting_url(host_url, "host_url") if host_url else None
        return MeetingLinks(participant_url=participant, host_url=host,
                            provider_status="external_link")

    def cancel_meeting(self, provider_meeting_id):
        return "cancelled_locally"


class EnvApiProvider:
    name = "env_api"

    def _configured(self) -> bool:
        s = get_settings()
        return bool(s.live_meeting_provider.strip()
                    and s.live_meeting_api_base_url.strip()
                    and s.live_meeting_api_key.strip())

    def status(self) -> dict:
        s = get_settings()
        if not self._configured():
            return {"provider": self.name, "configured": False,
                    "status": "not_configured",
                    "vendor": s.live_meeting_provider or None,
                    "detail": "Set LIVE_MEETING_PROVIDER, "
                              "LIVE_MEETING_API_BASE_URL and "
                              "LIVE_MEETING_API_KEY to enable API-created "
                              "meetings. External-link classes work without it."}
        return {"provider": self.name, "configured": True,
                "status": "configured_not_implemented",
                "vendor": s.live_meeting_provider,
                "detail": "Credentials are present but no vendor API client "
                          "is bundled in this build; meeting creation is "
                          "refused rather than faked. Use external_link."}

    def create_meeting(self, *, title, participant_url, host_url):
        status = self.status()
        raise HTTPException(503, {
            "message": "Env meeting provider is not available",
            "provider_status": status["status"],
            "detail": status["detail"]})

    def cancel_meeting(self, provider_meeting_id):
        return self.status()["status"]


def get_provider(provider_type: str) -> MeetingProvider:
    if provider_type == "external_link":
        return ExternalLinkProvider()
    if provider_type == "env_api":
        return EnvApiProvider()
    raise HTTPException(400, "provider_type must be external_link or env_api")


def provider_status() -> dict:
    return {"external_link": ExternalLinkProvider().status(),
            "env_api": EnvApiProvider().status(),
            "webrtc_classroom": {
                "status": "experimental",
                "detail": "Existing /classroom WebRTC is peer-to-peer mesh; "
                          "TURN/SFU are unconfigured unless env is set. "
                          "LMS live classes do not use it."}}
