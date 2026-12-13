
import json
import ollama

from hardware_tools import (
    discover_available_tools,
    execute_system_tool,
    get_fallback_hardware_info,
)


MODEL = "llama3.2:3b"

# Session memory
hardware_cache = {}
conversation_history = []


# --------------------------------------------------
# 1. QUESTION CATEGORY DETECTION
# --------------------------------------------------

TOOL_BY_CATEGORY = {
    "cpu": "get_cpu_info",
    "memory": "get_memory_summary",
    "memory_slots": "get_dmi_memory",
    "storage": "get_block_devices",
    "gpu": "get_gpu_info",
    "motherboard": None,  # No specific tool for motherboard; use DMI and system info
}

CATEGORY_KEYWORDS = {
    "cpu": (
        "cpu", "processor", "core", "thread",
        "architecture", "socket", "intel", "amd"
    ),
    "memory_slots": (
        "ram slot", "memory slot", "ram module",
        "memory module", "dimm", "sodimm"
    ),
    "memory": (
        "ram", "memory", "available memory",
        "free memory", "used memory"
    ),
    "storage": (
        "ssd", "hdd", "disk", "storage",
        "drive", "block device"
    ),
    "gpu": (
        "gpu", "graphics", "video card",
        "display controller"
    ),
   
"motherboard": [
    "motherboard",
    "mainboard",
    "baseboard",
    "bios",
    "system manufacturer",
    "system model",
    "computer manufacturer"
]
}


def detect_question_categories(question):
    """Identify relevant hardware categories using question keywords."""

    text = question.lower()
    categories = []

    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(keyword in text for keyword in keywords):
            categories.append(category)

    # RAM-slot questions should not also trigger general RAM inspection.
    if "memory_slots" in categories:
        categories = [
            category for category in categories
            if category != "memory"
        ]

    # If this is a follow-up without a new hardware keyword,
    # inherit the previous hardware topic.
    if not categories and conversation_history:
        previous_categories = conversation_history[-1].get(
            "categories", []
        )
        categories = previous_categories.copy()

    return categories


# --------------------------------------------------
# 2. LLM TOOL SELECTION
# --------------------------------------------------

def select_tools(question, available_tools):
    """Use the LLM to select tools, then validate its choices."""

    categories = detect_question_categories(question)

    # Determine which tools are relevant to the question.
    if categories:
        candidate_tools = [
        TOOL_BY_CATEGORY[category]
        for category in categories
        if TOOL_BY_CATEGORY.get(category) is not None
        and TOOL_BY_CATEGORY[category] in available_tools
    ]
    else:
     return None, categories

    tool_descriptions = {
        name: available_tools[name]["description"]
        for name in candidate_tools
    }

    selection_prompt = {
        "question": question,
        "relevant_categories": categories,
        "allowed_tool_ids": candidate_tools,
        "tool_descriptions": tool_descriptions,
        "cached_tools": list(hardware_cache.keys()),
        "recent_conversation": conversation_history[-6:],
    }

    response = ollama.chat(
        model=MODEL,
        format="json",
        messages=[
            {
                "role": "system",
                "content": """
You are a strict Linux hardware tool selector.

Determine whether the user's input is a genuine question about
computer hardware or system information.

Return JSON only in this exact structure:

{
    "is_hardware_question": true,
    "tool_ids": ["get_cpu_info"]
}

RULES:
Only select hardware inspection tools when the question requires
actual hardware or operating-system information.

Reject general knowledge, programming explanations, jokes,
greetings, and unrelated questions.

Never select a hardware tool merely to answer a general knowledge
question.
1. Select only IDs present in allowed_tool_ids.
2. Never create shell commands, scripts, arguments, or tool names.
3. Select the minimum number of tools necessary.
4. Normally select only ONE tool.
5. Select multiple tools only when the question explicitly
   requires multiple hardware categories.
6. For follow-up questions, use the recent conversation and
   relevant_categories to understand the subject.
7. If relevant cached data is sufficient, an empty tool_ids
   list is acceptable.
8. If the input is incomplete, unrelated, or not a hardware
   question, return is_hardware_question as false.
9. Do not guess the meaning of ambiguous input.
10. Return valid JSON only. Do not include explanations.
""",
            },
            {
                "role": "user",
                "content": json.dumps(selection_prompt),
            },
        ],
    )

    result = json.loads(response["message"]["content"])

    if not isinstance(result, dict):
        return None, categories

    if result.get("is_hardware_question") is not True:
        return None, categories

    selected = result.get("tool_ids", [])

    if not isinstance(selected, list):
        return [], categories

    safe_tools = []

    for tool_id in selected:
        if (
            isinstance(tool_id, str)
            and tool_id in candidate_tools
            and tool_id in available_tools
            and tool_id not in safe_tools
        ):
            safe_tools.append(tool_id)

    # If the model fails to select the relevant tool,
    # use the deterministic category mapping.
    if candidate_tools and not safe_tools:
        safe_tools = candidate_tools.copy()

    return safe_tools, categories


# --------------------------------------------------
# 3. CPU DATA NORMALIZATION
# --------------------------------------------------

def normalize_cpu_data(cpu_data):
    """Convert raw lscpu output into structured CPU information."""

    if not isinstance(cpu_data, dict) or "error" in cpu_data:
        return {}

    def get_number(key):
        value = cpu_data.get(key)

        try:
            return int(str(value).strip())
        except (TypeError, ValueError):
            return None

    sockets = get_number("Socket(s)")
    cores_per_socket = get_number("Core(s) per socket")
    threads_per_core = get_number("Thread(s) per core")
    logical_cpus = get_number("CPU(s)")

    total_cores = None

    if sockets is not None and cores_per_socket is not None:
        total_cores = sockets * cores_per_socket

    return {
        "processor_model": cpu_data.get("Model name"),
        "architecture": cpu_data.get("Architecture"),
        "sockets": sockets,
        "cores_per_socket": cores_per_socket,
        "total_physical_cores": total_cores,
        "threads_per_core": threads_per_core,
        "total_logical_cpus": logical_cpus,
    }


# --------------------------------------------------
# 4. MEMORY DATA NORMALIZATION
# --------------------------------------------------

def normalize_memory_data(memory_data):
    """Convert memory byte values into GiB using Python."""

    if not isinstance(memory_data, dict) or "error" in memory_data:
        return {}

    memory_gib = {}

    for key in (
        "total_bytes",
        "used_bytes",
        "free_bytes",
        "available_bytes",
    ):
        value = memory_data.get(key)

        if isinstance(value, (int, float)) and not isinstance(value, bool):
            memory_gib[key.replace("_bytes", "_gib")] = round(
                value / (1024 ** 3), 2
            )

    return memory_gib


# --------------------------------------------------
# 5. HARDWARE DATA COLLECTION AND CACHING
# --------------------------------------------------

def collect_hardware_data(selected_tools):
    """Execute permitted tools and reuse cached results."""

    current_data = {}

    for tool_id in selected_tools:

        if tool_id in hardware_cache:
            result = hardware_cache[tool_id]

        else:
            result = execute_system_tool(tool_id)

            # Cache only successful results.
            if isinstance(result, dict) and "error" not in result:
                hardware_cache[tool_id] = result

        current_data[tool_id] = result

    # Make previously collected CPU data available for follow-ups.
    cpu_data = hardware_cache.get("get_cpu_info")

    if cpu_data:
        current_data["normalized_cpu_data"] = normalize_cpu_data(
            cpu_data
        )

    # Make previously collected RAM data available for follow-ups.
    memory_data = hardware_cache.get("get_memory_summary")

    if memory_data:
        current_data["memory_summary_gib"] = normalize_memory_data(
            memory_data
        )

    # Include non-privileged system information.
    current_data["fallback_system_data"] = get_fallback_hardware_info()

    # Include previously collected hardware information.
    current_data["cached_hardware_data"] = hardware_cache.copy()

    return current_data


# --------------------------------------------------
# 6. ANSWER GENERATION
# --------------------------------------------------

def generate_answer(question, hardware_data):
    """Generate an answer grounded in collected hardware data."""

    response = ollama.chat(
        model=MODEL,
        messages=[
            {
                "role": "system",
                "content": """
You are a Linux Hardware Q&A Assistant.

Answer the user's question using only the supplied hardware data
and relevant conversation history.


GENERAL ACCURACY RULES:

1. Never invent hardware specifications.
2. Never assume missing values.
3. If information is unavailable, clearly say:
   "I cannot determine this hardware detail from the available system data."
4. Explain errors and hardware access limitations honestly.
5. Use simple, direct language.
6. Answer only what the user asked.
7. Output plain English, not JSON or XML.

STRICT RELEVANCE RULE:
- Answer only the specific hardware question asked.
- Do not include unrelated hardware information.
- For motherboard questions, use only motherboard, DMI,
  BIOS, and system manufacturer information.
- Never use GPU data to answer motherboard questions.
- If the requested information is unavailable, say so directly.
- Do not add unrelated suggestions or hardware details.
CPU RULES:

1. Use normalized_cpu_data as the authoritative CPU source
   whenever it is available.

2. total_physical_cores means the number of physical cores.

3. total_logical_cpus means the total logical processors
   reported by the operating system.

4. threads_per_core means the number of threads per core.

5. Never multiply total_logical_cpus by threads_per_core.

6. Never confuse sockets with cores.

7. If CPU(s) is available, use it as the authoritative
   logical CPU count.

8. Do not describe CPU family numbers as commercial
   processor generations.

9. For a question about cores and threads, report:
   - Physical cores
   - Total logical CPUs/threads
   - Threads per core, if available

MEMORY RULES:

1. Use memory_summary_gib when available.
2. total_gib means total memory.
3. available_gib means estimated memory available
   for applications without swapping.
4. free_gib means completely unused memory.
5. Do not confuse available memory with completely free memory.
6. Never label raw byte values as GiB, MiB, or TiB.
7. Do not recalculate values when normalized values exist.

STORAGE RULES:

1. Do not identify virtual disks as physical laptop SSDs.
2. Explain when the detected devices are virtual disks.
3. Never invent an SSD manufacturer or model.
4. Report only storage details present in the supplied data.

GPU RULES:

1. Do not identify a virtual graphics controller
   as the physical laptop GPU.
2. Distinguish detected virtual graphics devices
   from physical graphics hardware.

WSL RULES:

1. If the data indicates Microsoft Hyper-V or WSL,
   explain that WSL may not expose physical hardware details.
2. Do not claim WSL virtual devices represent physical hardware.

PHYSICAL RAM RULES:

1. Never calculate physical RAM slots from total RAM capacity.
2. If dmidecode fails, explain that the physical slot count
   cannot be verified through the available environment.

   
STRICT CPU ACCURACY RULES:

1. Use normalized_cpu_data as the authoritative source for CPU topology.
2. Never calculate physical cores by multiplying logical CPUs by threads per core.
3. Physical cores = sockets × cores per socket.
4. Logical CPUs = CPU(s) from lscpu.
5. Threads per core is a separate property.
6. Never override Python-calculated values with your own calculations.
7. If a normalized value is unavailable, explicitly say it cannot be determined.

RAM SLOT ACCURACY:
- Only report the number of physical RAM slots when the hardware data
  explicitly contains verified memory device or slot information.
- Never infer the number of slots from total RAM, available RAM,
  processor specifications, or incomplete output.
- If get_dmi_memory fails or returns no valid slot information,
  explicitly say that the number of physical RAM slots cannot be determined.
- Never guess a number.

GPU ACCURACY:
- Do not describe gpu_devices count as a physical GPU count.
- Report the exact GPU/controller name detected by lspci.
- If the detected device is Microsoft Basic Render Driver,
  explain that it may represent WSL graphics virtualization.
- Never claim it is the laptop's physical GPU.
- If physical GPU information is unavailable, explicitly say so.
MOTHERBOARD AND BIOS RULES:

1. Use only fallback_system_data.system for motherboard
   and BIOS information.

2. Use board_name as the motherboard name when available.

3. Use sys_vendor and product_name only for system manufacturer
   and system model information.

4. If the value is "Unavailable", empty, or missing,
   explicitly state that it cannot be determined.

5. Never use GPU, CPU, or storage information to identify
   the motherboard.

6. Do not invent motherboard manufacturers or model numbers.

FOLLOW-UP RULES:

1. Use relevant previous conversation information.
2. Reuse cached hardware data when appropriate.
3. Do not use unrelated cached information.
4. Do not invent a subject for ambiguous questions.

OUTPUT FORMAT:

Always respond in normal readable English.
Never return JSON objects or keys such as "answer" or "result".
Use short paragraphs or numbered lists when useful.
""",
            },
            {
                "role": "user",
                "content": json.dumps({
                    "question": question,
                    "hardware_data": hardware_data,
                    "recent_conversation": conversation_history[-6:],
                }),
            },
        ],
    )

    answer = response["message"]["content"].strip()

    # Handle accidental JSON-style model responses.
    try:
        parsed = json.loads(answer)

        if isinstance(parsed, dict):
            for key in ("answer", "result", "response"):
                if isinstance(parsed.get(key), str):
                    return parsed[key].strip()

    except json.JSONDecodeError:
        pass

    return answer


# --------------------------------------------------
# 7. COMMAND LINE INTERFACE
# --------------------------------------------------

def main():

    print("\n========================================")
    print("       LINUX HARDWARE Q&A ASSISTANT")
    print("========================================")

    print(f"Local AI model: {MODEL}")

    available_tools = discover_available_tools()

    print(f"Available hardware tools: {len(available_tools)}")

    if not available_tools:
        print("No hardware inspection tools are available.")
        return

    print("\nAsk a hardware question.")
    print("Type 'exit' or 'quit' to stop.\n")

    while True:

        try:
            question = input("You: ").strip()

            if question.lower() in ("exit", "quit"):
                print("\nAssistant: Goodbye!")
                break

            if not question:
                continue

            # Reject obvious incomplete inputs.
            if question.lower() in {
                "you", "u", "it", "what", "why", "how",
                "hello", "hi"
            }:
                print(
                    "\nAssistant: Please enter a complete hardware question.\n"
                )
                continue

            selected_tools, categories = select_tools(
                question,
                available_tools
            )

            if selected_tools is None:
                print(
                    "\nAssistant: Please enter a question about "
                    "your computer hardware or system information.\n"
                )
                continue

            print("\n[Selected permitted tools]")

            if selected_tools:
                for tool_id in selected_tools:
                    print(f"- {tool_id}")
            else:
                print("- No new tools required; checking cached information.")

            hardware_data = collect_hardware_data(selected_tools)

            answer = generate_answer(question, hardware_data)

            print("\nAssistant:")
            print(answer)

            conversation_history.append({
                "question": question,
                "answer": answer,
                "categories": categories,
            })

        except json.JSONDecodeError:
            print(
                "\nAssistant: The model returned an invalid "
                "tool-selection response. Please try again."
            )

        except ollama.ResponseError as error:
            print(f"\nOllama model error: {error}")

        except Exception as error:
            print(f"\nAssistant error: {error}")
            print("Check that Ollama is running and the model is available.")


if __name__ == "__main__":
    main()
