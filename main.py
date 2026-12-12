import sys
from PyQt6.QtWidgets import QApplication
from ui.island_window import DynamicIsland


def main():
    app = QApplication(sys.argv)
    island = DynamicIsland()
    island.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
