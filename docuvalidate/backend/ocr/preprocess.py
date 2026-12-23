import cv2
import numpy as np
from PIL import Image


def _estimate_skew_angle(gray: np.ndarray) -> float:
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(thresh > 0))
    if coords.shape[0] < 100:
        return 0.0
    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = -(90 + angle)
    elif angle > 45:
        angle = 90 - angle
    else:
        angle = -angle
    return float(angle)


def _rotate_image(image: np.ndarray, angle: float) -> np.ndarray:
    h, w = image.shape[:2]
    center = (w // 2, h // 2)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    cos, sin = abs(matrix[0, 0]), abs(matrix[0, 1])
    new_w, new_h = int((h * sin) + (w * cos)), int((h * cos) + (w * sin))
    matrix[0, 2] += (new_w / 2) - center[0]
    matrix[1, 2] += (new_h / 2) - center[1]
    return cv2.warpAffine(image, matrix, (new_w, new_h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def preprocess_image(pil_image: Image.Image, min_height: int = 1200) -> tuple[Image.Image, list[str]]:
    steps: list[str] = []
    rgb = pil_image.convert("RGB")
    img = cv2.cvtColor(np.array(rgb), cv2.COLOR_RGB2BGR)

    h, w = img.shape[:2]
    if h > 0 and w > 0 and (h < min_height or w < 1000):
        scale = min(max(min_height / h, 1000 / w), 2.5)
        if scale > 1.08:
            img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            steps.append(f"resized_{scale:.2f}x")

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    steps.append("grayscale")

    denoised = cv2.bilateralFilter(gray, d=7, sigmaColor=50, sigmaSpace=50)
    steps.append("noise_reduction")

    angle = _estimate_skew_angle(denoised)
    if 0.5 <= abs(angle) <= 15.0:
        denoised = _rotate_image(denoised, angle)
        steps.append(f"deskew_{angle:.2f}deg")

    thresh = cv2.adaptiveThreshold(denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15)
    steps.append("adaptive_threshold")

    return Image.fromarray(thresh), steps
