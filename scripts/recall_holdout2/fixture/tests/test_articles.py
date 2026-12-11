from newsroom import articles

EDITOR = {"name": "ed", "role": "editor"}


def test_publish_sets_status():
    article = articles.draft(EDITOR, "world", "Hello", "Body")
    assert articles.publish(EDITOR, article["id"])["status"] == "published"
