class ImageError(Exception):
    status_code = 422

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class UnsupportedImage(ImageError):
    status_code = 415


class ImageTooLarge(ImageError):
    status_code = 413


class ServiceBusy(ImageError):
    status_code = 503
