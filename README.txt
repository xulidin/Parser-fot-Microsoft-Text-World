Парсер кода репозитория microsoft/TextWorld
============================================

Что нужно: Python 3.9+ и git. Больше ничего ставить не надо.

Запуск (в папке, где лежит tw_parser.py):

  python3 tw_parser.py                            сводка по всему репозиторию (скачает его сам)
  python3 tw_parser.py --find make_game           найти классы/методы/функции по имени
  python3 tw_parser.py --module textworld/core.py подробно про один файл
  python3 tw_parser.py --json report.json         сохранить полный разбор в JSON
  python3 tw_parser.py --path ./TextWorld         разобрать уже скачанную копию

На Windows вместо python3 пишите python.

Код репозитория не запускается, файлы только читаются и разбираются модулем ast.
