from .discovery import discover_functions
from .executor import execute


def run():

    session = {}

    while True:

        functions = discover_functions()
        names = list(functions)

        print("\n=== Backtest_v4 Debug Console ===")

        for index, name in enumerate(names, start=1):
            print(f"{index}. {name}")

        print("0. 離開")

        choice = input("\n選擇函式：")

        if choice == "0":
            break

        if not choice.isdigit():
            print("無效輸入")
            continue

        index = int(choice) - 1

        if 0 <= index < len(names):
            execute(functions[names[index]], session)
        else:
            print("無效選項")
