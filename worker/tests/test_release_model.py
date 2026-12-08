from worker.pipeline import separate


def test_release_model_forgets_the_cached_model(monkeypatch):
    loads = []
    monkeypatch.setattr(separate, "get_model", lambda name: loads.append(name) or FakeModel())
    separate.load_model.cache_clear()

    separate.load_model()
    separate.load_model()
    separate.release_model()
    separate.load_model()

    assert loads == ["mdx_extra_q", "mdx_extra_q"]
    separate.load_model.cache_clear()


class FakeModel:
    def eval(self):
        return self
