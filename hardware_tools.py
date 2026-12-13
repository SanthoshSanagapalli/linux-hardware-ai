
import subprocess
import json
import re
import shutil
from pathlib import Path
from typing import Dict, Any


# Fixed command allowlist.
# The LLM can select tool names, but cannot provide shell commands.

ALLOW_LISTED_TOOLS = {
    "get_cpu_info": {
        "command": ["/usr/bin/lscpu"],
        "binary": "lscpu"
    },

    "get_block_devices": {
        "command": [
            "/usr/bin/lsblk",
            "-J",
            "-o",
            "NAME,SIZE,TYPE,MOUNTPOINT,MODEL,ROTA,TRAN"
        ],
        "binary": "lsblk"
    },

    "get_memory_summary": {
        "command": ["/usr/bin/free", "-b"],
        "binary": "free"
    },

    "get_gpu_info": {
        "command": ["/usr/bin/lspci"],
        "binary": "lspci"
    },

    "get_dmi_memory": {
        "command": [
            "/usr/sbin/dmidecode",
            "-t",
            "memory"
        ],
        "binary": "dmidecode"
    }
}


def discover_available_tools() -> Dict[str, Dict[str, str]]:
    available_tools = {}

    for tool_name, details in ALLOW_LISTED_TOOLS.items():
        binary_path = shutil.which(details["binary"])

        if binary_path:
            available_tools[tool_name] = {
                "description": f"Retrieve hardware information using {details['binary']}",
                "binary": binary_path
            }

    return available_tools


def parse_tool_output(tool_name: str, stdout: str) -> Dict[str, Any]:
    """Convert raw command output into structured data."""
    if tool_name == "get_block_devices":
        return json.loads(stdout)

    elif tool_name == "get_cpu_info":
        cpu_data = {}

        for line in stdout.splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                cpu_data[key.strip()] = value.strip()

        return cpu_data

    
    elif tool_name == "get_memory_summary":
        lines = stdout.splitlines()

        headers = lines[0].split()

        memory_line = next(
            (line for line in lines if line.startswith("Mem:")),
            None
        )

        if memory_line is None:
            return {"error": "Memory information unavailable"}

        values = memory_line.split()[1:]

        if len(headers) != len(values):
            return {"error": "Invalid memory output"}

        memory_data = dict(
            zip(headers, map(int, values))
        )

        return {
            "total_bytes": memory_data["total"],
            "used_bytes": memory_data["used"],
            "free_bytes": memory_data["free"],
            "shared_bytes": memory_data["shared"],
            "cached_bytes": memory_data["buff/cache"],
            "available_bytes": memory_data["available"]
        }


    elif tool_name == "get_gpu_info":
        devices = []

        for line in stdout.splitlines():
            if re.search(r"VGA compatible controller|3D controller|Display controller",
                         line, re.IGNORECASE):
                devices.append(line.strip())

        return {"gpu_devices": devices}

    elif tool_name == "get_dmi_memory":
        if not stdout.strip():
            return {
            "error": "No DMI memory information was returned."
        }

    devices = re.findall(
        r"Memory Device\s*\n(.*?)(?=\nMemory Device|\Z)",
        stdout,
        re.DOTALL
    )

    if not devices:
        return {
            "error": "No valid memory device information was found."
        }
        max_cap = re.search(
            r"Maximum Capacity:\s*(.+)",
            stdout
        )

        devices = re.findall(
            r"Memory Device\s*\n(.*?)(?=\nMemory Device|\Z)",
            stdout,
            re.DOTALL
        )

        installed = []

        for device in devices:
            size = re.search(r"Size:\s*(.+)", device)

            if size and "No Module Installed" not in size.group(1):
                installed.append(size.group(1).strip())

        return {
            "maximum_capacity": (
                max_cap.group(1).strip() if max_cap else "Unknown"
            ),
            "total_slots": len(devices),
            "used_slots": len(installed),
            "free_slots": len(devices) - len(installed),
            "installed_modules": installed
        }

    return {"raw_output": stdout}


def execute_system_tool(tool_name: str) -> Dict[str, Any]:
    available_tools = discover_available_tools()

    if (
    not isinstance(tool_name, str)
    or tool_name not in ALLOW_LISTED_TOOLS
    or tool_name not in available_tools
):
     return {
        "error": "Unauthorized or unavailable tool."
    }

    command = ALLOW_LISTED_TOOLS[tool_name]["command"].copy()
    command[0] = available_tools[tool_name]["binary"]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
            shell=False
        )

        return parse_tool_output(tool_name, result.stdout)

    except subprocess.TimeoutExpired:
        return {"error": f"Tool {tool_name} timed out."}

    except subprocess.CalledProcessError as error:
        return {"error": f"Command failed: {error.stderr.strip()}"}

    except (FileNotFoundError, OSError) as error:
        return {"error": f"Execution failed: {str(error)}"}

    except (ValueError, json.JSONDecodeError) as error:
        return {"error": f"Output parsing failed: {str(error)}"}

def get_fallback_hardware_info() -> Dict[str, Any]:
    fallback_data = {}

    # Read memory information from /proc/meminfo
    try:
        memory_info = {}

        with open("/proc/meminfo", "r") as file:
            for line in file:
                if ":" in line:
                    key, value = line.split(":", 1)
                    memory_info[key.strip()] = value.strip()

        fallback_data["memory"] = {
            "total": memory_info.get("MemTotal", "Unavailable"),
            "available": memory_info.get("MemAvailable", "Unavailable"),
            "free": memory_info.get("MemFree", "Unavailable")
        }

    except OSError:
        fallback_data["memory"] = {
            "error": "Cannot read /proc/meminfo"
        }

    # Read available DMI information from sysfs
    dmi_path = Path("/sys/class/dmi/id")

    dmi_fields = [
        "sys_vendor",
        "product_name",
        "board_name",
        "bios_vendor",
        "bios_version"
    ]

    system_info = {}

    for field in dmi_fields:
        try:
            value = (dmi_path / field).read_text().strip()
            system_info[field] = value if value else "Unavailable"
        except OSError:
            system_info[field] = "Unavailable"

    fallback_data["system"] = system_info

    return fallback_data