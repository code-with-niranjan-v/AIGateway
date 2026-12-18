"""Four tool calls and one final answer. Run with python test/four_rounds.py."""

import json
import os
from getpass import getpass
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx

# Fictional weekly usage in thousands of tokens, and sample USD rates per million.
USAGE = {"Engineering": (8000, 3000), "Support": (9000, 1000), "QA": (5000, 2000)}
RATES = {"standard": (0.40, 1.60), "economy": (0.15, 0.60)}
STEPS = [
    ("load_usage", "Load fictional weekly usage and pricing.", {}),
    ("rank_costs", "Calculate weekly spend for all teams on the standard plan.", {}),
    (
        "simulate_switch",
        "Switch the highest-spending team to economy for a forecast.",
        {"team": {"type": "string", "enum": list(USAGE)}},
    ),
    (
        "save_report",
        "Save the calculated figures and a short recommendation about the switch.",
        {"recommendation": {"type": "string"}},
    ),
]


def execute(name, args, state, directory):
    if name == "load_usage":
        return {"thousand_tokens_in_out": USAGE, "usd_per_million_in_out": RATES}
    if name == "rank_costs":
        usage = state["load_usage"]

        def cost(team, plan):
            tokens = usage["thousand_tokens_in_out"][team]
            rates = usage["usd_per_million_in_out"][plan]
            return round(sum(t * r for t, r in zip(tokens, rates)) / 1000, 2)

        costs = {team: cost(team, "standard") for team in USAGE}
        top = max(costs, key=costs.get)
        return {
            "weekly_usd": costs,
            "highest": top,
            "economy_usd_for_highest": cost(top, "economy"),
        }
    if name == "simulate_switch":
        ranking = state["rank_costs"]
        team = args["team"]
        if team != ranking["highest"]:
            raise ValueError("The model selected the wrong team for the forecast.")
        costs = ranking["weekly_usd"]
        savings = costs[team] - ranking["economy_usd_for_highest"]
        return {
            "team": team,
            "weekly_savings_usd": round(savings, 2),
            "annual_savings_usd": round(savings * 52, 2),
            "new_weekly_total_usd": round(sum(costs.values()) - savings, 2),
        }
    if name != "save_report":
        raise ValueError("Unknown tool")
    note = args["recommendation"]
    if not isinstance(note, str) or not note.strip():
        raise ValueError("Missing recommendation")
    forecast = state["simulate_switch"]
    with NamedTemporaryFile(
        "w",
        dir=directory,
        prefix="cost-report-",
        suffix=".md",
        encoding="utf-8",
        delete=False,
    ) as report:
        report.write("# Sample AI cost review\n\nWeekly spend by team (USD)\n\n")
        for team, amount in state["rank_costs"]["weekly_usd"].items():
            report.write(f"- {team} — ${amount:.2f}\n")
        report.write(
            f"\nSwitching {forecast['team']} to economy would save "
            f"${forecast['weekly_savings_usd']:.2f} a week or "
            f"${forecast['annual_savings_usd']:.2f} over 52 weeks. "
            f"New weekly total — ${forecast['new_weekly_total_usd']:.2f}.\n\n{note}\n"
        )
    print(f"Saved {report.name}")
    return {"saved": Path(report.name).name}


def run(client, directory):
    response = client.get("/v1/models")
    response.raise_for_status()
    model = response.json()["data"][0]
    caps = model["capabilities"]
    limit = caps.get("max_tool_rounds")
    if not caps["tool_calling"] or (limit is not None and limit < 4):
        raise ValueError(
            "Enable tool calling and allow at least four rounds or unlimited rounds."
        )
    messages = [
        {
            "role": "user",
            "content": "Audit fictional AI costs. Load usage, rank spend, simulate moving the highest spender "
            "to economy, then save a report with a recommendation. After saving, summarize savings.",
        }
    ]
    state = {}

    def complete(**options):
        res = client.post(
            "/v1/chat/completions",
            json={"model": model["id"], "messages": messages, **options},
        )
        res.raise_for_status()
        choice = res.json()["choices"][0]
        if choice.get("finish_reason") == "length":
            raise ValueError("Response truncated. Increase default output tokens.")
        return choice["message"]

    for index, (name, description, fields) in enumerate(STEPS, 1):
        print(f"Round {index}/4 — {name}")
        tool = {
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "strict": True,
                "parameters": {
                    "type": "object",
                    "properties": fields,
                    "required": list(fields),
                    "additionalProperties": False,
                },
            },
        }
        message = complete(
            tools=[tool],
            parallel_tool_calls=False,
            tool_choice={"type": "function", "function": {"name": name}},
        )
        calls = message.get("tool_calls") or []
        if (
            len(calls) != 1
            or calls[0]["type"] != "function"
            or calls[0]["function"]["name"] != name
        ):
            raise ValueError(f"Expected exactly one {name} call")
        call = calls[0]
        args = json.loads(call["function"]["arguments"])
        if not isinstance(args, dict) or args.keys() != fields.keys():
            raise ValueError(f"Unexpected arguments for {name}")
        state[name] = execute(name, args, state, directory)
        messages.extend(
            [
                {"role": "assistant", "content": None, "tool_calls": calls},
                {
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": json.dumps(state[name]),
                },
            ]
        )
    final = complete()
    if final.get("tool_calls") or not final.get("content"):
        raise ValueError("Expected a final summary after four tool rounds")
    print(final["content"])
    return directory / state["save_report"]["saved"]


if __name__ == "__main__":
    key = os.getenv("AI_GATEWAY_API_KEY") or getpass("Gateway developer API key: ")
    try:
        with httpx.Client(
            base_url="http://127.0.0.1:8000",
            trust_env=False,
            timeout=120,
            headers={"Authorization": "Bearer " + key.strip()},
        ) as client:
            run(client, Path(__file__).resolve().parent)
    except httpx.HTTPStatusError as exc:
        raise SystemExit(
            f"Gateway returned {exc.response.status_code}: {exc.response.text}"
        )
    except (ValueError, OSError, httpx.RequestError) as exc:
        raise SystemExit(str(exc))
