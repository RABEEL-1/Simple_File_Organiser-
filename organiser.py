
import os
import shutil
import threading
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


class OperationProgress:
    """Thread-safe cumulative counts for one organisation operation."""

    def __init__(self):
        self._lock = threading.Lock()
        self._files_detected = 0
        self._processed_count = 0
        self._organised_count = 0
        self._failed_operations = 0

    def set_detected(self, count):
        with self._lock:
            self._files_detected = max(0, int(count))

    def record_attempt(self, succeeded):
        with self._lock:
            self._processed_count += 1
            if succeeded:
                self._organised_count += 1
            else:
                self._failed_operations += 1

    def snapshot(self):
        with self._lock:
            return {
                "files_detected": self._files_detected,
                "processed_count": self._processed_count,
                "organised_count": self._organised_count,
                "failed_operations": self._failed_operations,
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


class OrganisationInterruptedError(Exception):
    def __init__(
        self,
        message,
        organised_count,
        errors,
        files_detected,
        processed_count,
        failed_operations
    ):
        super().__init__(message)
        self.organised_count = organised_count
        self.errors = list(errors)
        self.files_detected = files_detected
        self.processed_count = processed_count
        self.failed_operations = failed_operations


def organise_files(
    folder_path, progress_callback=None, delay_seconds=0.0, progress_state=None
):
    organised_count = 0
    errors = []
    failed_operations = 0
    processed_count = 0

    try:
        delay_seconds = max(0.0, float(delay_seconds))
        files = scan_files(folder_path)
    except OSError as error:
        errors.append(str(error))
        if progress_callback is not None:
            try:
                progress_callback(0, 0)
            except Exception as progress_error:
                raise OrganisationInterruptedError(
                    f"Progress reporting failed: {progress_error}",
                    organised_count,
                    errors,
                    0,
                    processed_count,
                    0
                ) from progress_error
        return organised_count, errors
    except Exception as error:
        errors.append(str(error))
        raise OrganisationInterruptedError(
            f"Unexpected error while scanning the folder: {error}",
            organised_count,
            errors,
            0,
            processed_count,
            0
        ) from error

    total_files = len(files)
    if progress_state is not None:
        progress_state.set_detected(total_files)
    if progress_callback is not None:
        try:
            progress_callback(processed_count, total_files)
        except Exception as error:
            errors.append(f"Progress reporting failed: {error}")
            raise OrganisationInterruptedError(
                str(error),
                organised_count,
                errors,
                total_files,
                processed_count,
                0
            ) from error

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
            if progress_state is not None:
                progress_state.record_attempt(True)

        except OSError as error:
            errors.append(f"{filename}: {error}")
            failed_operations += 1
            if progress_state is not None:
                progress_state.record_attempt(False)
        except Exception as error:
            processed_count += 1
            errors.append(f"{filename}: {error}")
            failed_operations += 1
            if progress_state is not None:
                progress_state.record_attempt(False)
            if progress_callback is not None:
                try:
                    progress_callback(processed_count, total_files)
                except Exception:
                    pass
            raise OrganisationInterruptedError(
                f"Unexpected error while processing {filename}: {error}",
                organised_count,
                errors,
                total_files,
                processed_count,
                failed_operations
            ) from error

        processed_count += 1
        try:
            if progress_callback is not None:
                progress_callback(processed_count, total_files)
            if delay_seconds:
                time.sleep(delay_seconds)
        except Exception as error:
            errors.append(f"Operation interrupted: {error}")
            raise OrganisationInterruptedError(
                str(error),
                organised_count,
                errors,
                total_files,
                processed_count,
                failed_operations
            ) from error

    return organised_count, errors
