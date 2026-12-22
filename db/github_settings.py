from db.connection import open_session
from db.tables import GithubSetting


def get_github_settings() -> dict | None:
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
    with open_session(commit=True) as session:
        setting = session.get(GithubSetting, 1)
        if setting is not None:
            setting.target_repository = target_repository


def delete_github_settings() -> None:
    with open_session(commit=True) as session:
        setting = session.get(GithubSetting, 1)
        if setting is not None:
            session.delete(setting)
