"""空间画像：用户自述的基础、目标与薄弱项。"""

from sqlalchemy.orm import Session

from app.errors import SpaceNotFound
from app.models import SpaceProfile
from app.repositories.spaces import SpaceRepository
from app.schemas import SpaceProfileUpdateRequest

DEFAULT_DAILY_MINUTES = 60


class ProfileService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.spaces = SpaceRepository(session)

    def get(self, space_id: str) -> SpaceProfile:
        self._require_space(space_id)
        profile = self.session.get(SpaceProfile, space_id)
        if profile is None:
            profile = SpaceProfile(
                space_id=space_id,
                daily_minutes=DEFAULT_DAILY_MINUTES,
                self_level="unknown",
                weak_topic_ids=[],
            )
            self.session.add(profile)
            self.session.commit()
        return profile

    def update(
        self, space_id: str, payload: SpaceProfileUpdateRequest
    ) -> SpaceProfile:
        profile = self.get(space_id)
        profile.exam_date = payload.exam_date
        profile.daily_minutes = payload.daily_minutes
        profile.self_level = payload.self_level
        profile.weak_topic_ids = list(dict.fromkeys(payload.weak_topic_ids))
        profile.notes = payload.notes
        self.session.commit()
        self.session.refresh(profile)
        return profile

    def _require_space(self, space_id: str) -> None:
        if self.spaces.get(space_id) is None:
            raise SpaceNotFound()
