# User guide

## Work on a project

The logo opens the landing screen. The project name opens the dashboard with all projects owned by your session. The initial TaskFlow workspace contains an earlier recorded run. Its existing logs are marked as recorded. Click **Run** or **Test** to run the saved code again.

Use the left rail for projects, files, search, agents, test results, security reports, history and GitHub. On phones, use the bottom tabs for files, editor, assistant and projects. Additional reports are available through the assistant and workspace guide. Open the avatar for settings and registration. A guest session expires after seven days.

Click a path to open a tab. Create a source file with the add-file icon. Save with Ctrl+S or Command+S, or the visible save control. Saving creates a checkpoint. Existing test files and test configuration are immutable through patches. New tests should be included with their content on import or via the file API. Search with Ctrl+K or Command+K. Open the symbol report for call relationships and structural observations.

In the assistant, use the plus button to include a file name as retrieval context. Demo mode recognizes requests to run, test, debug, review or scan. Other demo questions return indexed summaries. The clock button shows recent conversations. In model mode the assistant proposes an edit using the prompt and relevant snippets. Approve only when the provider and source sharing are acceptable.

**Run** opens the preview. **Run script** starts main.py, app.py, src/main.py or a package entry point inside a new container. Web templates issue a local in-process request and exit. **Test** runs pytest with coverage. **Debug** executes and tests, saves each validated repair as a version, and repeats within the attempt limit. Use the bottom panel’s full report control to see complete logs. A cancelled or interrupted workflow retains the last completed checkpoint. Resume starts a new run from that checkpoint. Use History to compare or restore versions. Restoration retains protected tests.

**Export** downloads saved source only. Unsaved editor text and temporary runtime files are excluded. The GitHub view offers explicit import and draft PR creation for an authorized repository. Review source and destination first. The target needs an existing default branch. No merge or force-push is performed. Files under .github are omitted from draft commits.

## Three demonstrations

### Attendance

Create a Python script called Attendance and keep the default attendance brief. Generate, then inspect main.py and tests/test_attendance.py. Click **Run**. In **1 · Input**, enter 50 for **Total classes** and 35 for **Classes attended**. Click **Calculate attendance**. In **2 · Output**, the calculator shows 70.0%. Change the numbers and calculate again. To run the original example with its saved defaults, select **Run original script** and then **Run script**.

![Attendance calculator with editable fields and output](preview.png)

The calculator form recognizes the bundled attendance example and calls the saved function in a disposable container. Your source stays unchanged. There is no automatic eligibility threshold.

### Interactive Python

For Python scripts using input(), enter one answer per line before starting or wait for the prompt in Output and type a response in the live input field. Press Enter to send a line. Only simple literal prompts are detected ahead of time. Avoid entering secrets. Input may appear in program logs. The wall-clock timeout includes time spent waiting for answers. **Stop** cancels execution. **Restart** launches a fresh process after the previous run ends. The expand icon fills the browser window.

### Calculator tests

 Tests cover complete attendance, zero, rounding, invalid counts and invalid types. Export the ZIP.

### Repair an imported bug

From the repository root make a sample ZIP with the following Python code. Run it only to prepare this known fixture.

~~~python
from zipfile import ZipFile
with ZipFile("addition.zip", "w") as z:
    z.writestr("main.py", "def add(a, b):\n    return a - b\n")
    z.writestr("tests/test_math.py", "from main import add\n\ndef test_add():\n    assert add(4, 3) == 7\n")
~~~

Choose **Import** and upload addition.zip. Click **Debug** and approve checkpointed changes. The first test fails. The deterministic repair changes subtraction to addition, then reruns the test. Open Debug and the full report to inspect the original failure and patch. Compare versions in History.

### Task API

Create a FastAPI project. Inspect main.py, the routes and SQLite query module, and the generated README. Run checks /health. The eight tests exercise CRUD, invalid input and missing records. Export, inspect the code and follow the README in a trusted environment to serve it on loopback. Each workspace run uses a fresh database.

The demo does not implement arbitrary requirements such as a complete authenticated student information system. Configure a model for custom code and review the results. Java, machine learning and React generation are outside the supported execution profiles.
