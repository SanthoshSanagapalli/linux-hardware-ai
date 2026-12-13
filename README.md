# Linux Hardware Q&A Assistant

An AI-powered Linux hardware information assistant built using Python and Ollama. It accepts natural-language questions about system hardware, identifies the relevant hardware inspection tools, retrieves system information, and generates easy-to-understand answers.

## Features

- Ask questions about computer hardware using natural language.
- Retrieve CPU information, including processor details and core counts.
- Retrieve RAM usage and memory information.
- Identify available storage devices.
- Retrieve GPU information exposed to the Linux environment.
- Retrieve DMI memory information when system permissions allow.
- Select hardware tools based on the user's question.
- Restrict tool execution through a predefined allowlist.
- Handle unavailable hardware information and tool errors.

## Technologies Used

- Python
- Ollama
- Llama 3.2 (3B)
- Linux
- Regular Expressions
- Subprocess

## Project Structure

```text
linux-hardware-ai/
│
├── hardware_assistant.py
├── hardware_tools.py
├── test_hardware.py
├── test_ollama.py
└── README.md
```

### File Description

| File                    | Responsibility                                                                    |
| ----------------------- | --------------------------------------------------------------------------------- |
| `hardware_assistant.py` | Main assistant logic, question analysis, tool selection, and response generation. |
| `hardware_tools.py`     | Hardware information retrieval functions.                                         |
| `test_hardware.py`      | Tests hardware inspection functionality.                                          |
| `test_ollama.py`        | Tests communication with the Ollama model.                                        |

## Architecture and Workflow

1. The user enters a hardware-related question.
2. The assistant identifies the relevant hardware category.
3. The tool-selection logic selects an approved hardware inspection tool.
4. The selected tool retrieves system information.
5. The retrieved information is passed to the Ollama model.
6. The model generates a natural-language response.

## Hardware Inspection Tools

The project includes tools for retrieving:

- CPU information
- Memory information
- Storage device information
- GPU information
- DMI memory information

## Security

- Uses a predefined tool allowlist.
- Does not allow the language model to execute arbitrary shell commands.
- Uses subprocess execution with `shell=False`.
- Applies execution timeouts to hardware commands.
- Rejects unsupported or unrelated tool requests.
- Restricts hardware inspection to approved functions.

## Installation and Execution

### Prerequisites

- Python 3.14 or compatible version
- Ollama installed on the system
- Linux environment
- Required hardware utilities: `lscpu`, `lsblk`, `free`, `lspci`, and `dmidecode`

### 1. Clone the repository

```bash
git clone https://github.com/SanthoshSanagapalli/linux-hardware-ai/edit/main/README.md
cd linux-hardware-ai
```

### 2. Create a virtual environment

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Python dependencies

```bash
python -m pip install -r requirements.txt
```

### 4. Install and start Ollama

Install Ollama and ensure its service is running.

```bash
ollama serve
```

### 5. Download the AI model

```bash
ollama pull llama3.2:3b
```

### 6. Run the assistant

```bash
python hardware_assistant.py
```

## Testing

Test Ollama connectivity:

```bash
python test_ollama.py
```

Test hardware information retrieval:

```bash
python test_hardware.py
```

## Example Questions

- What processor does my computer use?
- How many physical CPU cores do I have?
- How many logical CPUs are available?
- What is my total RAM?
- How much RAM is currently available?
- What storage devices are detected?
- Which GPU is available?
- What is my system architecture?

## Limitations

- Hardware information depends on the permissions and capabilities of the operating system.
- Some physical hardware details may not be exposed inside virtualized environments such as WSL2.
- DMI memory information may require elevated system permissions.
- GPU and storage information reported inside WSL2 may represent virtual devices rather than the physical laptop hardware.

## Future Enhancements

- Improve hardware information coverage.
- Add support for more Linux hardware components.
- Improve error reporting and diagnostic information.
- Expand automated testing.
- Improve the assistant's conversational experience.

## Project Status

Core hardware inspection, AI-based tool selection, and security validation have been implemented and tested.
