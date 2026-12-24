
import os
import shutil
import time

FILE_CATEGORIES = {
    "Images": [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"],
    "Documents": [".pdf", ".doc", ".docx", ".txt", ".xlsx", ".pptx"],
    "Audio": [".mp3", ".wav", ".aac", ".flac"],
    "Videos": [".mp4", ".mov", ".avi", ".mkv"],
    "Archives": [".zip", ".rar", ".7z", ".tar"],
    "Executables & Installers": [".exe", ".msi"],
    "Other": []
}

def get_file_category(filename):
    extension = os.path.splitext(filename)[1].lower()

    for category, extensions in FILE_CATEGORIES.items():
        if extension in extensions:
            return category

    return "Other"


def scan_files(folder_path):
    files = []
    with os.scandir(folder_path) as entries:
        for entry in entries:
            if not entry.is_file():
                continue

            extension = os.path.splitext(entry.name)[1].lower()
            category = get_file_category(entry.name)
            files.append((entry.name, extension, category, entry.path))

    return files

def organise_files(folder_path, progress_callback=None, delay_seconds=0.0):
    organised_count = 0
    errors = []
    processed_count = 0

    try:
        delay_seconds = max(0.0, float(delay_seconds))
        files = scan_files(folder_path)
    except OSError as error:
        errors.append(str(error))
        if progress_callback is not None:
            progress_callback(0, 0)
        return organised_count, errors

    total_files = len(files)
    if progress_callback is not None:
        progress_callback(processed_count, total_files)

    for filename, _extension, category, source_path in files:
        try:
            destination_folder = os.path.join(
                folder_path, category
            )

            os.makedirs(destination_folder, exist_ok=True)

            destination = os.path.join(
                destination_folder, filename
            )

            # Prevent overwriting files with the same name.
            if os.path.exists(destination):
                name, extension = os.path.splitext(filename)
                counter = 1

                while os.path.exists(destination):
                    new_name = f"{name}_{counter}{extension}"
                    destination = os.path.join(
                        destination_folder, new_name
                    )
                    counter += 1

            shutil.move(source_path, destination)
            organised_count += 1

        except OSError as error:
            errors.append(f"{filename}: {error}")

        processed_count += 1
        if progress_callback is not None:
            progress_callback(processed_count, total_files)
        if delay_seconds:
            time.sleep(delay_seconds)

    return organised_count, errors
