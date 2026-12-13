
from hardware_tools import (
    discover_available_tools,
    execute_system_tool,
    get_fallback_hardware_info
)


def main():
    print("\n===== AVAILABLE HARDWARE TOOLS =====")

    tools = discover_available_tools()

    for name, details in tools.items():
        print(f"{name}: Available")

    print("\n===== REGISTERED TOOL COUNT =====")
    print(len(tools))

    print("\n===== CPU INFORMATION =====")
    print(execute_system_tool("get_cpu_info"))

    print("\n===== MEMORY INFORMATION =====")
    print(execute_system_tool("get_memory_summary"))

    print("\n===== STORAGE INFORMATION =====")
    print(execute_system_tool("get_block_devices"))

    print("\n===== GPU INFORMATION =====")
    print(execute_system_tool("get_gpu_info"))

    print("\n===== PHYSICAL MEMORY INFORMATION =====")
    print(execute_system_tool("get_dmi_memory"))

    print("\n===== FALLBACK HARDWARE INFORMATION =====")
    print(get_fallback_hardware_info())

    print("\n===== SECURITY TEST =====")
    print(execute_system_tool("delete_all_files"))


if __name__ == "__main__":
    main()
