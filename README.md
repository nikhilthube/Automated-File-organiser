# File Organizer

Sort a folder into images, documents, videos, audio, archives, apps, and other
files. The tool **previews by default** and never moves or deletes originals.

## Try it

Use Python 3.10 or newer. From the project folder:

```powershell
# Preview (writes nothing)
py file_organizer.py "C:\\Users\\You\\Downloads" "C:\\Users\\You\\Organized"

# Copy after reviewing the preview
py file_organizer.py "C:\\Users\\You\\Downloads" "C:\\Users\\You\\Organized" --apply
```

Use `python3` instead of `py` on macOS or Linux. You can omit the two paths
to enter them at prompts. Choose separate, non-nested folders.

The tool keeps the original subfolder structure inside each category. If an
identical copy is already there, it skips it. If a file with the same name has
different contents, the new copy gets a suffix such as `report (2).pdf`. Links
and special files are skipped. A partial run reports errors and exits nonzero;
you can fix the folder or permission and run it again.

## Run checks

```text
python -m unittest -v
```
