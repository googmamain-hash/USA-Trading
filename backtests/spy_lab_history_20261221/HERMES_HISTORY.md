# Hermes | SPY history continuity audit only | 21 Dec 2026

Use a clean copy of SPY_Lab from the Codex workspace. Keep all earlier reports intact. No broker connection, orders, schedules, accounts, subscriptions, P&L or changes to rules. Review usage terms and provenance at https://github.com/anahatsingh-ui/options-dataset-hist before fetching. SPY only. One yearly file at a time, with prior pilot attribution to Philipp D. Dubach. The Windows temporary-file handle issue in pilot.py is corrected here.

In PowerShell from the clean copy use:

    $py='C:\Users\HOME\AppData\Local\hermes\hermes-agent\venv\Scripts\python.exe'
    & $py .\verify.py
    & $py .\history.py 2024
    & $py .\history.py 2020 2021 2022 2023 2025 --fetch

Run the last command only if the 2024 pilot matches. Existing 2024 file is read from its original pilot directory. Expected 247 candidate windows, 227 entries, 135 passing both sides at both marks, 63 entries with usable prior premiums before the half-year exclusion. Use the original SPY anchor calendar windows.csv. 2022 has two missing prior closes, leave them missing. Do not download or execute external code. If a yearly file fails, record the error and continue remaining years individually. Return annual coverage CSVs and counts, exact location of yearly files, source links, abnormal dates and any discrepancies. Do not replace missing contracts. Keep 2024 development results separate. Test availability only for future, separately frozen strategies.
