const element = (id) => document.getElementById(id);
const source = element("source");
const stage = element("stage");
const selection = element("selection");
let start = null;
let sourceUrl = null;
let resultUrl = null;

const mode = () => document.querySelector("input[name=mode]:checked").value;
const formatBytes = (size) =>
  size < 1048576 ? `${Math.round(size / 1024)} КБ` : `${(size / 1048576).toFixed(1)} МБ`;

function showMessage(text, isError = false) {
  element("message").textContent = text;
  element("message").classList.toggle("error", isError);
}

function drawSelection() {
  const [x, y, width, height] = ["x", "y", "width", "height"].map((id) => Number(element(id).value));
  const scale = source.clientWidth / source.naturalWidth;
  const visible = mode() === "crop" && !source.hidden && width > 0 && height > 0;
  selection.hidden = !visible;
  if (!visible) return;
  selection.style.left = `${x * scale}px`;
  selection.style.top = `${y * scale}px`;
  selection.style.width = `${width * scale}px`;
  selection.style.height = `${height * scale}px`;
}

function updateMode() {
  const cropping = mode() === "crop";
  element("position").hidden = !cropping;
  element("hint").hidden = !cropping;
  element("aspect-row").hidden = cropping;
  element("width").required = cropping;
  element("height").required = cropping;
  stage.classList.toggle("cropping", cropping);
  drawSelection();
}

function pointerPosition(event) {
  const box = source.getBoundingClientRect();
  const limit = (value, max) => Math.min(Math.max(value, 0), max);
  return {
    x: Math.round(limit((event.clientX - box.left) / box.width, 1) * source.naturalWidth),
    y: Math.round(limit((event.clientY - box.top) / box.height, 1) * source.naturalHeight),
  };
}

element("file").addEventListener("change", () => {
  const file = element("file").files[0];
  if (sourceUrl) URL.revokeObjectURL(sourceUrl);
  source.hidden = !file;
  element("source-info").textContent = "";
  if (!file) return drawSelection();
  sourceUrl = URL.createObjectURL(file);
  source.src = sourceUrl;
  source.onload = () => {
    element("source-info").textContent = `${source.naturalWidth}×${source.naturalHeight}, ${formatBytes(file.size)}`;
    showMessage("");
    drawSelection();
  };
  source.onerror = () => showMessage("Браузер не може показати цей файл", true);
});

document.querySelectorAll("input[name=mode]").forEach((item) => item.addEventListener("change", updateMode));
["x", "y", "width", "height"].forEach((id) => element(id).addEventListener("input", drawSelection));
window.addEventListener("resize", drawSelection);

stage.addEventListener("pointerdown", (event) => {
  if (mode() !== "crop" || source.hidden) return;
  start = pointerPosition(event);
  stage.setPointerCapture(event.pointerId);
});
stage.addEventListener("pointermove", (event) => {
  if (!start) return;
  const end = pointerPosition(event);
  element("x").value = Math.min(start.x, end.x);
  element("y").value = Math.min(start.y, end.y);
  element("width").value = Math.abs(end.x - start.x);
  element("height").value = Math.abs(end.y - start.y);
  drawSelection();
});
stage.addEventListener("pointerup", () => { start = null; });
stage.addEventListener("pointercancel", () => { start = null; });

element("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const operation = mode();
  const body = new FormData();
  body.append("file", element("file").files[0]);
  const fields = operation === "crop" ? ["x", "y", "width", "height"] : ["width", "height"];
  fields.forEach((id) => {
    if (element(id).value !== "") body.append(id, element(id).value);
  });
  if (operation === "resize") body.append("keep_aspect", element("aspect").checked);
  body.append("output_format", element("format").value);
  body.append("quality", element("quality").value);
  element("submit").disabled = true;
  showMessage("Обробка…");
  try {
    const response = await fetch(`/api/v1/images/${operation}`, {
      method: "POST",
      headers: { "X-API-Key": element("key").value },
      body,
    });
    if (!response.ok) {
      const problem = await response.json().catch(() => ({}));
      throw new Error(typeof problem.detail === "string" ? problem.detail : "Перевірте значення параметрів");
    }
    const blob = await response.blob();
    if (resultUrl) URL.revokeObjectURL(resultUrl);
    resultUrl = URL.createObjectURL(blob);
    element("result").src = resultUrl;
    element("result").hidden = false;
    const size = response.headers.get("X-Result-Size").replace("x", "×");
    element("result-info").textContent = `${size}, ${formatBytes(blob.size)}`;
    const extension = { "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp" }[blob.type];
    element("download").href = resultUrl;
    element("download").download = `${operation}.${extension}`;
    element("download").hidden = false;
    showMessage("Готово");
  } catch (error) {
    showMessage(error instanceof TypeError ? "Немає зв’язку із сервером" : error.message, true);
  } finally {
    element("submit").disabled = false;
  }
});

updateMode();
