/** 상태 조회 자체가 실패했음을 알린다. "연결 안 됨" 과 구분해야 사용자가 불필요한
 *  재연결을 시도하지 않는다 — 서버가 503(온디맨드 DB 정지)일 때 이 경로를 탄다. */
function showGithubStatusError(iconButton, statusBadge, connectInner, message) {
  showDisconnectedGithubUi(iconButton, statusBadge, connectInner);
  const errorElement = document.getElementById('github-status-error');
  if (errorElement) {
    errorElement.textContent = `GitHub 연결 상태를 확인하지 못했습니다: ${message}`;
  }
}

function showDisconnectedGithubUi(iconButton, statusBadge, connectInner) {
  setGithubMenuLabel(iconButton, 'GitHub 연결');
  statusBadge.classList.add('hidden');
  connectInner.classList.remove('hidden');
}

/** 접힌 메뉴에서는 글자가 안 보여 이름표와 말풍선도 같은 말로 맞춘다. */
function setGithubMenuLabel(iconButton, label) {
  document.getElementById('github-menu-label').textContent = label;
  iconButton.setAttribute('aria-label', label);
  iconButton.title = label;
}

function showConnectedGithubUi(
  iconButton,
  statusBadge,
  connectInner,
  username
) {
  setGithubMenuLabel(iconButton, 'GitHub 연결됨');
  statusBadge.classList.remove('hidden');
  connectInner.classList.add('hidden');
  document.getElementById('github-username-badge').textContent = `@${username}`;
}

async function loadGithubRepositories(repositorySelect, targetRepository) {
  try {
    const repositoryData = await fetchJsonOk(
      '/auth/github/repos',
      undefined,
      '저장소 목록 로딩 실패'
    );
    const repositories = (repositoryData.repositories || []).map(
      repository => ({
        value: repository.full_name,
        label: `${repository.full_name}${repository.private ? ' (비공개)' : ''}`,
      })
    );
    fillSelect(
      repositorySelect,
      [{value: '', label: '저장소 선택...'}].concat(repositories),
      targetRepository || ''
    );
  } catch (e) {
    // 실패 이유를 option 으로 보인다 — 삼키면 빈 select 만 남아 원인을 알 수 없다.
    fillSelect(repositorySelect, [{value: '', label: e.message}]);
  }
}

async function saveGithubRepository(repository) {
  const messageElement = document.getElementById('github-repository-msg');
  try {
    await fetchJsonOk(
      '/auth/github/repo',
      {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({repository}),
      },
      '저장소 변경 실패'
    );
    if (messageElement) {
      messageElement.textContent = '저장소를 저장했습니다.';
      messageElement.className = 'action-msg ok';
    }
  } catch (e) {
    if (messageElement) {
      messageElement.textContent = e.message;
      messageElement.className = 'action-msg bad';
    }
  }
}

async function loadGithubStatus() {
  const iconButton = document.getElementById('github-icon-btn');
  const statusBadge = document.getElementById('github-status-badge');
  const connectInner = document.getElementById('github-connect-inner');
  try {
    const data = await fetchJsonOk(
      '/auth/github/status',
      undefined,
      'GitHub 상태 조회 실패'
    );
    if (!data.connected) {
      showDisconnectedGithubUi(iconButton, statusBadge, connectInner);
      return;
    }
    showConnectedGithubUi(iconButton, statusBadge, connectInner, data.username);
    const repositorySelect = document.getElementById(
      'github-repository-select'
    );
    await loadGithubRepositories(repositorySelect, data.target_repository);
    if (!repositorySelect.dataset.bound) {
      // 데이터 로딩 함수 안에서 리스너를 걸면 재호출 시 누적된다.
      repositorySelect.dataset.bound = '1';
      repositorySelect.addEventListener('change', () => {
        if (repositorySelect.value)
          saveGithubRepository(repositorySelect.value);
      });
    }
  } catch (e) {
    showGithubStatusError(iconButton, statusBadge, connectInner, e.message);
  }
}

function setGithubDropdown(isOpen) {
  document
    .getElementById('github-dropdown')
    ?.classList.toggle('hidden', !isOpen);
  document
    .getElementById('github-icon-btn')
    ?.setAttribute('aria-expanded', String(isOpen));
}

document.getElementById('github-icon-btn')?.addEventListener('click', event => {
  event.stopPropagation();
  const dropdown = document.getElementById('github-dropdown');
  setGithubDropdown(dropdown.classList.contains('hidden'));
});

document.addEventListener('click', event => {
  const wrapper = document.querySelector('.github-wrap');
  if (wrapper && !wrapper.contains(event.target)) setGithubDropdown(false);
});

document.getElementById('github-connect-btn')?.addEventListener('click', () => {
  window.location.href = '/auth/github';
});

document
  .getElementById('github-disconnect-btn')
  ?.addEventListener('click', async () => {
    if (!confirm('GitHub 연결을 해제하시겠습니까?')) return;
    try {
      await fetchJsonOk('/auth/github', {method: 'DELETE'}, '연결 해제 실패');
    } catch (e) {
      const messageElement = document.getElementById('github-repository-msg');
      if (messageElement) {
        messageElement.textContent = e.message;
        messageElement.className = 'action-msg bad';
      }
      return; // 실패했는데 새로고침하면 해제된 것처럼 보인다
    }
    location.reload();
  });

(function () {
  const parameters = new URLSearchParams(location.search);
  if (parameters.get('github') === 'connected') {
    history.replaceState({}, '', '/');
  } else if (parameters.get('github') === 'error') {
    alert('GitHub 연결에 실패했습니다. 다시 시도해주세요.');
    history.replaceState({}, '', '/');
  }
})();

loadGithubStatus();
