from db.connection import open_session
from db.tables import GithubSetting


def get_github_settings() -> dict | None:
    """연결한 GitHub 계정의 토큰·사용자 이름·고른 저장소를 돌려준다. 연결하지 않았으면 None."""
    with open_session() as session:
        setting = session.get(GithubSetting, 1)
        if setting is None or not setting.access_token:
            return None
        return {
            "access_token": setting.access_token,
            "github_username": setting.github_username,
            "target_repository": setting.target_repository,
        }


def save_github_settings(access_token: str, github_username: str, target_repository: str = "") -> None:
    """GitHub 연결을 저장한다. target_repository 를 비우면 고른 저장소도 지워진다."""
    with open_session(commit=True) as session:
        setting = session.get(GithubSetting, 1)
        if setting is None:
            session.add(
                GithubSetting(
                    id=1,
                    access_token=access_token,
                    github_username=github_username,
                    target_repository=target_repository,
                )
            )
            return
        setting.access_token = access_token
        setting.github_username = github_username
        setting.target_repository = target_repository


def update_github_target_repository(target_repository: str) -> None:
    """풀이를 올릴 저장소만 바꾼다. 연결한 계정이 없으면 아무것도 하지 않는다."""
    with open_session(commit=True) as session:
        setting = session.get(GithubSetting, 1)
        if setting is not None:
            setting.target_repository = target_repository


def delete_github_settings() -> None:
    """GitHub 연결을 토큰까지 지운다."""
    with open_session(commit=True) as session:
        setting = session.get(GithubSetting, 1)
        if setting is not None:
            session.delete(setting)
