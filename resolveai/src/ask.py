"""Try it: python -m src.ask "Can I return an item after 45 days?" """
import json
import sys

from src.agents.knowledge import answer_question

if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "How long do refunds take?"
    print(json.dumps(answer_question(q), indent=2))
