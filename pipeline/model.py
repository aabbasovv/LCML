import mlflow


class ShopAgent(mlflow.pyfunc.PythonModel):
    def __init__(self, spec):
        self.spec = spec

    def predict(self, context, model_input):
        from contextlib import closing
        from agent.core import ask
        from agent.db import connect
        from agent.llm import LocalLLM

        llm = LocalLLM(model=self.spec["model"])
        results = []
        for item in model_input:
            with closing(connect()) as db:
                results.append(
                    ask(
                        db,
                        llm,
                        item["text"],
                        item.get("email"),
                        today=self.spec["today"],
                        prompt=self.spec["prompt"],
                    )
                )
        return results
