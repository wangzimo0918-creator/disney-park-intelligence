from typing import Any
import json

import requests
import streamlit as st
from pydantic_ai import Agent
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.providers.google import GoogleProvider



st.set_page_config(
    page_title="Disney World Agent",
    page_icon="🏰",
    layout="wide"
)

st.title("🏰 Disney World Park Agent")
st.write(
    "Ask the agent to analyze live Magic Kingdom wait times, compare "
    "attractions, and build a wait-time-efficient itinerary."
)

API_URL = "https://queue-times.com/parks/6/queue_times.json"



def get_ride_data() -> list[dict[str, Any]]:
    """Get current Magic Kingdom attraction data from the Queue-Times API."""
    response = requests.get(API_URL, timeout=15)
    response.raise_for_status()
    data = response.json()

    rides: list[dict[str, Any]] = []

    # The API groups many attractions by themed land.
    for land in data.get("lands", []):
        land_name = land.get("name", "Unknown")

        for ride in land.get("rides", []):
            rides.append({
                "Attraction": ride.get("name", "Unknown"),
                "Land": land_name,
                "Open": ride.get("is_open", False),
                "Wait Time": ride.get("wait_time"),
                "Last Updated": ride.get("last_updated")
            })

    # Some attractions may be listed outside the land groups.
    for ride in data.get("rides", []):
        rides.append({
            "Attraction": ride.get("name", "Unknown"),
            "Land": "Other",
            "Open": ride.get("is_open", False),
            "Wait Time": ride.get("wait_time"),
            "Last Updated": ride.get("last_updated")
        })

    return rides


# Tool 1: Original data-processing function

def get_open_rides() -> list[dict[str, Any]]:
    """
    Return Magic Kingdom attractions that are currently open and have
    a reported wait time. Each result includes the attraction, land,
    wait time, and last update.
    """
    rides = get_ride_data()
    open_rides: list[dict[str, Any]] = []

    for ride in rides:
        if ride["Open"] and ride["Wait Time"] is not None:
            open_rides.append(ride)

    open_rides.sort(key=lambda ride: ride["Wait Time"])
    return open_rides


# Tool 2: Original data-processing function

def calculate_wait_summary() -> dict[str, Any]:
    """
    Calculate wait-time statistics for currently open Magic Kingdom
    attractions with reported wait times. Return the number of open
    attractions, average wait, shortest wait, and longest wait.
    """
    open_rides = get_open_rides()
    wait_times: list[int] = []

    for ride in open_rides:
        wait_times.append(ride["Wait Time"])

    if len(wait_times) == 0:
        return {
            "open_attractions": 0,
            "average_wait": None,
            "shortest_wait": None,
            "longest_wait": None
        }

    return {
        "open_attractions": len(wait_times),
        "average_wait": round(sum(wait_times) / len(wait_times), 1),
        "shortest_wait": min(wait_times),
        "longest_wait": max(wait_times)
    }


# Tool 3: AI-assisted extra tool — attraction comparison

def compare_attractions(attraction_names: list[str]) -> dict[str, Any]:
    """
    Compare selected Magic Kingdom attractions using their current
    Queue-Times wait times. Attraction names are matched without
    regard to capitalization. Returns matching rides sorted from
    shortest to longest wait, plus names that were not found.
    """
    # AI-assisted code: retrieve the live data and compare requested names.
    rides = get_ride_data()
    requested_names = [name.strip().lower() for name in attraction_names]
    matches: list[dict[str, Any]] = []
    not_found: list[str] = []

    for requested_name in requested_names:
        found_ride = None

        for ride in rides:
            if ride["Attraction"].strip().lower() == requested_name:
                found_ride = ride
                break

        if found_ride is None:
            not_found.append(requested_name)
        else:
            matches.append(found_ride)

    matches.sort(
        key=lambda ride: (
            ride["Wait Time"] is None,
            ride["Wait Time"] if ride["Wait Time"] is not None else 0
        )
    )

    return {
        "compared_attractions": matches,
        "not_found": not_found
    }


# Tool 4: AI-assisted extra tool — smart itinerary

def create_smart_itinerary(
    max_wait_minutes: int = 45,
    number_of_rides: int = 5,
    preferred_land: str = "All Lands"
) -> dict[str, Any]:
    """
    Create a simple Magic Kingdom ride itinerary using current wait times.
    Selects open attractions at or below the requested maximum wait,
    optionally filters by land, and orders rides from shortest to
    longest wait. This optimizes for posted wait time, not walking distance.
    """
    # AI-assisted code: filter and rank live rides for a simple itinerary.
    rides = get_open_rides()
    selected_rides: list[dict[str, Any]] = []

    for ride in rides:
        land_matches = (
            preferred_land.strip().lower() == "all lands"
            or ride["Land"].strip().lower() == preferred_land.strip().lower()
        )

        if land_matches and ride["Wait Time"] <= max_wait_minutes:
            selected_rides.append(ride)

    selected_rides.sort(key=lambda ride: ride["Wait Time"])
    itinerary = selected_rides[:max(0, number_of_rides)]

    return {
        "requested_max_wait_minutes": max_wait_minutes,
        "preferred_land": preferred_land,
        "requested_number_of_rides": number_of_rides,
        "itinerary": itinerary,
        "rides_found": len(itinerary),
        "note": (
            "This itinerary ranks rides by posted wait time. "
            "It does not calculate walking distance, ride duration, "
            "show schedules, or park operating hours."
        )
    }



api_key = st.secrets["GOOGLE_API_KEY"]

model = GoogleModel(
    "gemini-3.5-flash-lite",
    provider=GoogleProvider(api_key=api_key)
)

agent = Agent(
    model,
    tools=[
        get_open_rides,
        calculate_wait_summary,
        compare_attractions,
        create_smart_itinerary
    ],
    instructions="""
    You are Disney World Park Agent, an assistant for Magic Kingdom.

    You have four tools:
    1. get_open_rides: retrieve currently open attractions and their wait times.
    2. calculate_wait_summary: calculate statistics for open attractions.
    3. compare_attractions: compare attractions named by the user.
    4. create_smart_itinerary: make a wait-time-efficient ride list.

    Use the tools whenever a question needs current attraction data or
    calculations. Do not invent wait times or claim that you checked data
    unless you called the relevant tool.

    Explain that wait times are estimates and can change. If a requested
    attraction is not found, say so. Do not claim the itinerary minimizes
    walking distance; it only ranks eligible rides by posted wait time.

    Be friendly, clear, and concise. Stay focused on Walt Disney World.
    """
)



if "disney_agent_chat_messages" not in st.session_state:
    st.session_state.disney_agent_chat_messages = []

if "disney_agent_history" not in st.session_state:
    st.session_state.disney_agent_history = []



def extract_tool_activity(messages: list[Any]) -> list[dict[str, Any]]:
    """Collect tool-call names, arguments, and returned results from a run."""
    activity: list[dict[str, Any]] = []

    for message in messages:
        parts = getattr(message, "parts", [])

        for part in parts:
            part_kind = getattr(part, "part_kind", "")

            if part_kind == "tool-call":
                activity.append({
                    "tool": getattr(part, "tool_name", "Unknown tool"),
                    "arguments": getattr(part, "args", {})
                })

            elif part_kind == "tool-return":
                tool_name = getattr(part, "tool_name", "Unknown tool")
                tool_result = getattr(part, "content", None)

                # Attach the result to the most recent call of this tool.
                for item in reversed(activity):
                    if item["tool"] == tool_name and "result" not in item:
                        item["result"] = tool_result
                        break

    return activity


def display_tool_activity(activity: list[dict[str, Any]]) -> None:
    """Display the tools used by the agent and the results they returned."""
    if not activity:
        st.caption("No tools were called for this response.")
        return

    with st.expander("🔧 See which tools the agent used", expanded=True):
        for index, item in enumerate(activity, start=1):
            st.markdown(f"**Step {index}: `{item['tool']}`**")

            st.caption("Arguments")
            st.json(item.get("arguments", {}))

            st.caption("Tool result")
            result = item.get("result", "No result was recorded.")

            if isinstance(result, (dict, list)):
                st.json(result)
            else:
                st.write(result)


# ------------------------------------------------------------
# Display previous conversation
# ------------------------------------------------------------

for message in st.session_state.disney_agent_chat_messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

        if message["role"] == "assistant" and message.get("tools"):
            display_tool_activity(message["tools"])


prompt = st.chat_input(
    "Ask about live waits, compare rides, or plan your visit..."
)

if prompt:
    st.session_state.disney_agent_chat_messages.append({
        "role": "user",
        "content": prompt
    })

    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        try:
            with st.spinner("Checking the park data and planning..."):
                result = agent.run_sync(
                    prompt,
                    message_history=st.session_state.disney_agent_history
                )

                response = result.output
                st.session_state.disney_agent_history = result.all_messages()
                tool_activity = extract_tool_activity(result.new_messages())

            st.markdown(response)
            display_tool_activity(tool_activity)

        except requests.exceptions.RequestException:
            response = (
                "I couldn't retrieve the latest attraction data from "
                "Queue-Times. Please try again in a little while."
            )
            tool_activity = []
            st.error(response)

        except Exception as e:
            response = f"Error: {type(e).__name__}: {str(e)}"
            tool_activity = []
            st.error(response)
            st.exception(e)

    st.session_state.disney_agent_chat_messages.append({
        "role": "assistant",
        "content": response,
        "tools": tool_activity
    })



with st.sidebar:
    st.header("Disney Agent")
    st.write("Magic Kingdom · Live Queue-Times data")

    if st.button("Clear Conversation"):
        st.session_state.disney_agent_chat_messages = []
        st.session_state.disney_agent_history = []
        st.rerun()

    st.divider()
    st.caption("Data source: Queue-Times.com")
    st.caption("Live wait times are estimates and may change.")
