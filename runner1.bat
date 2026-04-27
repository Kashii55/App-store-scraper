@echo off

echo Installing requirements...
pip install -r requirements.txt

echo Running spider...
python -m scrapy crawl play

pause
