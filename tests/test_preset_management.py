"""保存方法の分離、旧APIとの競合防止、更新日時を検証する。"""

from concurrent.futures import ThreadPoolExecutor

from test_preset_editor import EDITOR, bundled, client, create, draft, get, match

__all__ = ["bundled", "client"]


def test_legacy_post_only_creates_and_cannot_overwrite(client, bundled):
    """旧APIでも同一IDの二度目のPOSTは既存の内容を変えない。"""
    identity = "legacy-create"
    path = f"/api/presets/{identity}"
    result = client.post(path, json=draft(bundled, "最初のひな型")["spec"])
    assert result.status_code == 200, result.text
    assert result.json()["id"] == identity
    item = get(client, f"{EDITOR}/{identity}")
    assert item["spec"] == result.json()["spec"]
    assert item["updated_at"] is not None
    assert client.post(path, json=draft(item, "書き換え候補")["spec"]).status_code == 409
    assert client.post(EDITOR, json={"id": identity, **draft(item, "別の候補")}).status_code == 409
    assert get(client, f"{EDITOR}/{identity}") == item


def test_legacy_and_editor_create_race_allow_only_one_write(client, bundled):
    """両方の入口が同じIDを同時に使っても登録されるのは片方だけ。"""
    identity = "shared-create"
    old = draft(bundled, "旧入口")
    new = draft(bundled, "新入口")
    with ThreadPoolExecutor(max_workers=2) as pool:
        legacy = pool.submit(client.post, f"/api/presets/{identity}", json=old["spec"])
        editor = pool.submit(client.post, EDITOR, json={"id": identity, **new})
        pair = (legacy.result(), editor.result())
    assert sorted(response.status_code for response in pair) in ([200, 409], [201, 409])
    saved = next(response.json() for response in pair if response.is_success)
    assert get(client, f"{EDITOR}/{identity}")["spec"] == saved["spec"]


def test_same_content_save_changes_updated_at_and_revision(client, bundled):
    """同じ内容で保存した場合でも、更新日時が変われば古い版を拒否する。"""
    item = create(client, bundled)
    path = f"{EDITOR}/{item['id']}"
    payload = {"spec": item["spec"], "tags": item["tags"]}
    result = client.put(path, json=payload, headers=match(item))
    assert result.status_code == 200, result.text
    current = result.json()
    assert current["spec"] == item["spec"] and current["tags"] == item["tags"]
    assert current["updated_at"] != item["updated_at"]
    assert current["revision"] != item["revision"]
    assert client.put(path, json=payload, headers=match(item)).status_code == 412
