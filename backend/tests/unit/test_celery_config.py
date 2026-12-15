from app.workers import tasks
from app.workers.celery_app import SMOKE_TASK_NAME, celery_app


def test_smoke_task_is_registered_under_its_public_name() -> None:
    assert SMOKE_TASK_NAME in celery_app.tasks


def test_queue_carries_ids_as_json_and_results_stay_out_of_redis() -> None:
    conf = celery_app.conf
    assert conf.task_serializer == "json"
    assert list(conf.accept_content) == ["json"]
    assert conf.task_ignore_result is True
    assert conf.task_acks_late is True
    assert conf.worker_prefetch_multiplier == 1
    assert conf.worker_concurrency == 1
    assert conf.task_soft_time_limit < conf.task_time_limit
    assert conf.broker_transport_options["visibility_timeout"] > conf.task_time_limit


def test_smoke_task_signature_takes_only_an_id() -> None:
    import inspect

    params = list(inspect.signature(tasks.smoke.run).parameters)
    assert params == ["smoke_run_id"]
