"""Once a brain has a model, a person's message never waits for training: what others taught it is learned in the
background, and the message is answered with the model already there."""

import threading
import time

import pytest

from app.engine.ml import intent as intent_mod
from app.engine.ml.retrain import Retrainer


def test_one_training_at_a_time_and_a_failure_keeps_going():
    r = Retrainer("t")
    gate, ran = threading.Event(), []

    def slow():
        gate.wait(5)
        ran.append(1)

    assert r.start(slow) is True
    assert r.start(slow) is False             # already training: no second job
    gate.set()
    r.wait(5)
    assert ran == [1] and not r.running

    def broken():
        raise RuntimeError("bad examples")

    assert r.start(broken) is True            # logged, never raised into a request
    r.wait(5)
    assert r.start(lambda: ran.append(2)) is True
    r.wait(5)
    assert ran == [1, 2]


@pytest.mark.parametrize("module", ["app.products.dbaba.dbknow.brain", "app.products.sheetu.officeknow.brain"])
def test_recogniser_answers_with_the_old_model_while_the_new_one_trains(module, monkeypatch):
    import importlib

    brain = importlib.import_module(module)
    brain._retrainer.wait(60)                 # nothing left over from an earlier test
    old = brain._train()                      # the start-up model
    texts, labels = brain._training()
    taught = (texts + ["ek bilkul naya sawaal jo kisi ne sikhaya"], labels + [labels[0]])
    monkeypatch.setattr(brain, "_training", lambda: taught)

    gate, real_fit = threading.Event(), brain._fit
    monkeypatch.setattr(brain, "_fit", lambda *a: (gate.wait(10), real_fit(*a))[1])

    started = time.monotonic()
    brain.recognize("query bahut slow hai")
    assert time.monotonic() - started < 2     # answered at once, not after training
    assert brain._model is old                # with the model it already had

    gate.set()
    brain._retrainer.wait(60)
    assert brain._model is not old            # the new teaching is in now
    assert brain._fingerprint == brain._fingerprint_of(*taught)
    monkeypatch.undo()
    brain._train()                            # leave the module as the other tests expect it


def test_intent_model_answers_with_the_old_model_while_the_new_one_trains(tmp_path, monkeypatch):
    model = intent_mod.IntentModel(path=tmp_path / "intent.joblib")
    old = model.load()
    texts, labels = intent_mod.training_examples()
    taught = (texts + ["kisi ne sikhaya naya tareeka"], labels + [labels[0]])
    monkeypatch.setattr(intent_mod, "training_examples", lambda include_learned=True: taught)

    gate, real_train = threading.Event(), model.train
    monkeypatch.setattr(model, "train", lambda *a: (gate.wait(10), real_train(*a))[1])
    model._checked = 0.0                      # as if two minutes have passed since the last look

    started = time.monotonic()
    assert model.load() is old
    assert time.monotonic() - started < 2

    gate.set()
    model._retrainer.wait(60)
    assert model.load() is not old
    assert model._fp == intent_mod._fingerprint(*taught)
