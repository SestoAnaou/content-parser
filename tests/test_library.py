from parserapp.library import Library
from parserapp.notes import markdown, rules


def sample():
    return dict(
        id="x",
        platform="web",
        content_id="abc",
        url="https://example.org",
        title="示范文章",
        author="小红",
        body="测试全文搜索。建议核查数据。限时优惠 80%。",
        transcript=[dict(text="人工智能的讨论", start=75)],
    )


def test_search_and_export(tmp_path):
    db = Library(tmp_path)
    item = sample()
    item["notes"] = rules(item)
    db.save(item, ["alias"])
    assert db.cached("alias") == "x"
    for q in ("示范", "全文搜索", "人工智能", "讨论", "建", "%"):
        assert len(db.search(q)) == 1
    assert db.search(author="红", platform="web", tag="人工智能")
    assert not db.search(date_from="9999-01-01")
    assert not db.search(date_to="2000-01-01")
    assert not db.search(q='" OR *')
    assert item["notes"]["marketing"] and item["notes"]["checks"]
    content = markdown(item)
    for phrase in [
        "示范文章",
        "原链接",
        "https://example.org",
        "01:15",
        "人工智能",
        "一句话结论",
    ]:
        assert phrase in content
    db.patch(
        "x", {"favorite": True, "notes": {**item["notes"], "summary": "用户编辑内容"}}
    )
    db.save(item, ["alias"])
    assert len(db.search(favorite=True, q="用户编辑")) == 1
    assert not db.search(favorite=True, platform="x")


def test_ocr_sources_and_index(tmp_path):
    db = Library(tmp_path)
    item = sample()
    item["image_text"] = ["第一张图标题\n苹果和梨", "图文课程\n相机参数说明"]
    item["notes"] = rules(item)
    assert item["notes"]["points"][1].startswith("[图 2]")
    assert "图 2 · 文字识别" in markdown(item)
    db.save(item, ["abc"])
    assert db.search("相机参数")
