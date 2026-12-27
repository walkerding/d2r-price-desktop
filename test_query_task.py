"""No live requests. Exercise the same Qt signal contract for all engines."""
import unittest
from unittest.mock import Mock
from PySide6.QtWidgets import QApplication
from query_task import QueryTask


class TaskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def collect(self, task):
        events = []
        for key in ("progress","notice","partial","completed","failed","cancelled","finished"):
            getattr(task,key).connect(lambda *args, name=key: events.append((name,*args)))
        task.start()
        self.assertTrue(task.wait(3000))
        self.app.processEvents()
        self.assertEqual(events[-1],("finished",))
        self.assertGreaterEqual(task.elapsed_seconds,0)
        return events

    def test_dispatch(self):
        for slug in ("", "griffons-eye"):
            runner = Mock(return_value={"pool_size":0})
            task = QueryTask(runner, 123, slug=slug)
            self.assertEqual(self.collect(task),[("completed",{"pool_size":0}),("finished",)])
            self.assertEqual(runner.call_args.args, (slug,123) if slug else (123,))
            self.assertEqual(set(runner.call_args.kwargs),{"cancelled","progress"})

    def test_batches(self):
        def run(settings, *, progress, cancelled, partial_callback, notice_callback):
            progress("working")
            notice_callback({"total_pages":10})
            partial_callback({"pool_size":1})
            return {"pool_size":2}
        events = self.collect(QueryTask(run,None,batched=True))
        self.assertEqual([e[0] for e in events],["progress","notice","partial","completed","finished"])

    def test_cancel_before_start(self):
        runner = Mock()
        task = QueryTask(runner,None)
        task.cancel()
        self.assertEqual(self.collect(task),[("cancelled",),("finished",)])
        runner.assert_not_called()

    def test_failure(self):
        for runner in (Mock(side_effect=ValueError("fault")),Mock(return_value=None)):
            events = self.collect(QueryTask(runner,None))
            self.assertEqual([e[0] for e in events],["failed","finished"])
            self.assertIn("Error",events[0][1])
