import uuid
from dataclasses import dataclass

from fastapi import Depends

from app.models.workspace import Workspace


@dataclass
class CurrentUser:
    id: uuid.UUID
    email: str
    workspace_id: uuid.UUID
    role: str

    @classmethod
    def stub(cls) -> "CurrentUser":
        return cls(
            id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            email="dev@local",
            workspace_id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            role="owner",
        )


async def get_current_user() -> CurrentUser:
    return CurrentUser.stub()


async def get_current_workspace(
    current_user: CurrentUser = Depends(get_current_user),
) -> Workspace:
    return Workspace(
        id=current_user.workspace_id,
        name="Default Workspace",
    )


CurrentUserDep = Depends(get_current_user)
CurrentWorkspaceDep = Depends(get_current_workspace)


__all__ = [
    "CurrentUser",
    "CurrentUserDep",
    "CurrentWorkspaceDep",
    "Workspace",
    "get_current_user",
    "get_current_workspace",
]
