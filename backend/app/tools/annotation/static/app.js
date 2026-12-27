"use strict";
// Shows one prepared clip and sends what the person does. Every label rule, coordinate and angle is
// worked out by the server (labels.py, geometry.py); this file only draws the answer.

const WORDS = {
  // phases
  approach: "Chạy đà",
  preparation: "Chuẩn bị",
  swing: "Vung chân",
  follow_through: "Kết thúc động tác",
  // actions
  not_stated: "Chưa chọn",
  one_kick: "Một cú sút",
  no_action: "Không có cú sút",
  multiple_actions: "Nhiều hành động",
  unknown: "Không xác định",
  // landmarks
  left_shoulder: "Vai trái",
  right_shoulder: "Vai phải",
  left_elbow: "Khuỷu tay trái",
  right_elbow: "Khuỷu tay phải",
  left_wrist: "Cổ tay trái",
  right_wrist: "Cổ tay phải",
  left_hip: "Hông trái",
  right_hip: "Hông phải",
  left_knee: "Gối trái",
  right_knee: "Gối phải",
  left_ankle: "Cổ chân trái",
  right_ankle: "Cổ chân phải",
  // angles
  left_knee_angle: "Góc gối trái",
  right_knee_angle: "Góc gối phải",
  left_hip_angle: "Góc hông trái",
  right_hip_angle: "Góc hông phải",
  left_elbow_angle: "Góc khuỷu trái",
  right_elbow_angle: "Góc khuỷu phải",
  trunk_lean_image_plane: "Độ nghiêng thân",
  landmark_not_visible: "có điểm không nhìn thấy",
  point_missing: "còn thiếu điểm",
  points_coincide: "các điểm trùng nhau",
  // problems
  action_not_stated: "Chọn clip có hành động gì.",
  marks_without_one_kick: "Mốc chỉ dùng khi clip có đúng một cú sút.",
  phase_without_boundary: "Giai đoạn này chưa có mốc nào.",
  phase_overlap: "Mốc bị chồng hoặc sai thứ tự.",
  contact_before_swing: "Chạm bóng đang nằm trước lúc vung chân.",
  contact_without_swing: "Đã chọn không có vung chân nên mục này phải để trống.",
  contact_after_swing: "Chạm bóng nằm hẳn sau lúc vung chân. Sửa mốc, hoặc ghi lý do ở Ghi chú.",
  nothing_labelled: "Chưa có nhãn nào để xuất.",
  // refused edits
  unknown_edit: "Thao tác không hợp lệ.",
  invalid_frame: "Khung hình không hợp lệ.",
  frame_without_time: "Khung này không có thời gian nên không đặt được mốc. Chọn khung bên cạnh.",
  invalid_uncertainty: "Sai số phải ít nhất bằng một khung hình, hoặc 0,5 px với điểm khớp.",
  unknown_landmark: "Điểm khớp không hợp lệ.",
  outside_picture: "Bấm vào bên trong khung hình.",
  invalid_value: "Giá trị không hợp lệ, hoặc hai đoạn bị che chồng nhau.",
  nothing_there: "Không có gì để xóa.",
  nothing_to_undo: "Không còn bước nào để hoàn tác.",
  not_valid: "Chưa xuất được. Sửa các mục ở cuối trang.",
  draft_changed_elsewhere: "Bản nháp đang mở ở cửa sổ khác. Tải lại trang rồi làm tiếp.",
  storage_failed: "Không lưu được. Kiểm tra dung lượng ổ đĩa rồi thử lại.",
  // places a problem points at
  action: "Hành động",
  contact: "Chạm bóng",
  kicking_side: "Chân sút",
  deepest_knee_bend: "Gập gối sâu nhất",
};
const STATES = { unlabelled: "Chưa đánh giá", unknown: "Không xác định", absent: "Không có" };
const SVG = "http://www.w3.org/2000/svg";
const $ = (id) => document.getElementById(id);

let state = null;
let frame = 0;
let pictures = [];
let view = null; // the visible part of the picture, in display pixels
let playing = null;
let coverFrom = null;
let drag = null;
let queue = Promise.resolve();

const word = (code) => WORDS[code] || code;
const number = (value, digits) => value.toLocaleString("vi-VN", { maximumFractionDigits: digits });

function make(tag, text, onclick) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (onclick) node.addEventListener("click", onclick);
  return node;
}

function say(text, bad = false) {
  $("message").textContent = text;
  $("message").classList.toggle("bad", bad);
}

// Talking to the server, one step after the other

function send(what, body = {}) {
  queue = queue.then(async () => {
    let answer;
    try {
      const response = await fetch(what, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      answer = await response.json();
    } catch {
      say("Mất kết nối với công cụ. Thay đổi cuối chưa được lưu.", true);
      return false;
    }
    if (answer.error) {
      say(word(answer.error), true);
      render();
      return false;
    }
    state = answer.state;
    say(answer.exported ? exportedText(answer.exported) : "");
    $("saved").textContent = "Đã lưu nháp";
    render();
    return true;
  });
  return queue;
}

const edit = (type, more = {}) => send("edit", { type, ...more });

function exportedText({ version, new: isNew, files }) {
  const start = isNew ? `Đã xuất bản ${version}: ` : `Nhãn không đổi, vẫn là bản ${version}: `;
  const end = files.dataset ? "" : " Chưa có file cho bộ đánh giá vì nhãn này không có mốc hay góc.";
  return start + files.annotation + end;
}

// Frames

const frames = () => state.clip.frames;

function show(index) {
  frame = Math.max(0, Math.min(frames().length - 1, index));
  render();
}

function play() {
  if (playing !== null) {
    cancelAnimationFrame(playing);
    playing = null;
    render();
    return;
  }
  if (frame === frames().length - 1) frame = 0;
  // The clock follows the real timestamps, so a variable rate plays as it was filmed.
  let clock = frames()[frame].pts_ms ?? 0;
  let before = performance.now();
  const tick = (now) => {
    clock += (now - before) * Number($("speed").value);
    before = now;
    let index = frame;
    while (index + 1 < frames().length && (frames()[index + 1].pts_ms ?? 0) <= clock) index += 1;
    if (index !== frame) show(index);
    if (frame === frames().length - 1) {
      playing = null;
      render();
    } else playing = requestAnimationFrame(tick);
  };
  playing = requestAnimationFrame(tick);
  render();
}

function stepTo(index) {
  if (playing !== null) play();
  show(index);
}

// Picture and points: the visible part is centred and as large as it fits, on both layers

function draw() {
  const { width, height } = state.clip;
  const box = $("stage").getBoundingClientRect();
  const dots = window.devicePixelRatio || 1;
  const canvas = $("picture");
  canvas.width = Math.round(box.width * dots);
  canvas.height = Math.round(box.height * dots);
  const scale = Math.min(box.width / view.width, box.height / view.height) * dots;
  const left = (canvas.width - view.width * scale) / 2;
  const top = (canvas.height - view.height * scale) / 2;
  const picture = pictures[frame];
  if (picture.complete && picture.naturalWidth) {
    const context = canvas.getContext("2d");
    context.beginPath();
    context.rect(left, top, view.width * scale, view.height * scale);
    context.clip();
    context.drawImage(picture, left - view.x * scale, top - view.y * scale, width * scale, height * scale);
  }

  const overlay = $("overlay");
  overlay.setAttribute("viewBox", `${view.x} ${view.y} ${view.width} ${view.height}`);
  overlay.replaceChildren();
  for (const [name, spot] of Object.entries(pointsHere())) {
    if (spot.not_visible) continue;
    const at = { x: spot.x * width, y: spot.y * height };
    if (at.x < view.x || at.x > view.x + view.width) continue;
    if (at.y < view.y || at.y > view.y + view.height) continue;
    const pixel = dots / scale;
    for (const [kind, radius] of [["ring", spot.uncertainty_px], ["dot", 2 * pixel], ["grab", 9 * pixel]]) {
      const circle = document.createElementNS(SVG, "circle");
      circle.setAttribute("cx", at.x);
      circle.setAttribute("cy", at.y);
      circle.setAttribute("r", radius);
      circle.classList.add(kind);
      circle.classList.toggle("chosen", name === $("landmark").value && kind === "ring");
      circle.dataset.name = name;
      overlay.append(circle);
    }
    const title = document.createElementNS(SVG, "title");
    title.textContent = word(name);
    overlay.lastChild.append(title);
  }
}

const pointsHere = () => state.draft.points[String(frame)] || {};

function inStage(event) {
  const box = $("overlay").getBoundingClientRect();
  return { x: event.clientX - box.left, y: event.clientY - box.top, width: box.width, height: box.height };
}

async function placeAt(event) {
  const landmark = $("landmark").value;
  const isNew = !pointsHere()[landmark];
  const placed = await edit("click", {
    frame,
    landmark,
    uncertainty_px: Number($("point-error").value),
    stage: inStage(event),
    view,
  });
  if (placed && isNew) nextLandmark();
}

function nextLandmark() {
  const all = state.vocabulary.landmarks;
  const start = all.indexOf($("landmark").value);
  const free = all.map((_, i) => all[(start + 1 + i) % all.length]).find((name) => !pointsHere()[name]);
  if (free) $("landmark").value = free;
  render();
}

function wholeView() {
  view = { x: 0, y: 0, width: state.clip.width, height: state.clip.height };
}

function moveView(x, y, width) {
  const { width: full, height: tall } = state.clip;
  width = Math.max(full / 40, Math.min(full, width));
  const height = (width * tall) / full;
  view = {
    x: Math.max(0, Math.min(full - width, x)),
    y: Math.max(0, Math.min(tall - height, y)),
    width,
    height,
  };
  draw();
}

function zoom(event) {
  event.preventDefault();
  const at = inStage(event);
  const scale = Math.min(at.width / view.width, at.height / view.height);
  const dx = (at.x - (at.width - view.width * scale) / 2) / scale;
  const dy = (at.y - (at.height - view.height * scale) / 2) / scale;
  const factor = event.deltaY > 0 ? 1.25 : 0.8;
  const width = Math.max(state.clip.width / 40, Math.min(state.clip.width, view.width * factor));
  const kept = width / view.width; // the spot under the pointer stays under the pointer
  moveView(view.x + dx * (1 - kept), view.y + dy * (1 - kept), width);
}

function press(event) {
  if (event.button !== 0) return;
  if (playing !== null) play();
  $("overlay").setPointerCapture(event.pointerId);
  const name = event.target.dataset && event.target.dataset.name;
  if (!event.shiftKey && name) $("landmark").value = name;
  drag = { x: event.clientX, y: event.clientY, view, pan: event.shiftKey, name };
  render();
}

function move(event) {
  if (!drag || !drag.pan) return;
  const at = inStage(event);
  const scale = Math.min(at.width / view.width, at.height / view.height);
  const { x, y, width } = drag.view;
  moveView(x - (event.clientX - drag.x) / scale, y - (event.clientY - drag.y) / scale, width);
}

function release(event) {
  if (!drag) return;
  const { pan, name, x, y } = drag;
  const moved = Math.hypot(event.clientX - x, event.clientY - y) > 3;
  drag = null;
  if (!pan && (!name || moved)) placeAt(event); // a click on a point only chooses it
}

// The panel

const at = (index) => `khung ${index} · ${number(frames()[index].pts_ms, 0)} ms`;
const markText = (mark) => `${at(mark.frame)} ± ${mark.uncertainty_ms} ms`;

function markHere(type, more) {
  const given = $("mark-error").value;
  return edit(type, { ...more, frame, ...(given ? { uncertainty_ms: Number(given) } : {}) });
}

function renderPhases() {
  $("phases").replaceChildren(
    ...state.vocabulary.phases.map((phase) => {
      const said = state.draft.phases[phase];
      const row = document.createElement("tr");
      row.append(make("td", word(phase)));
      for (const boundary of ["start", "end"]) {
        const cell = document.createElement("td");
        const mark = said[boundary];
        if (mark) {
          cell.append(
            make("button", markText(mark), () => stepTo(mark.frame)),
            make("button", "Xóa", () => edit("clear_boundary", { phase, boundary })),
          );
        }
        cell.append(make("button", "Đặt ở đây", () => markHere("set_boundary", { phase, boundary })));
        row.append(cell);
      }
      const cell = document.createElement("td");
      if (said.state === "marked") cell.textContent = "Có mốc";
      else {
        const choice = document.createElement("select");
        choice.setAttribute("aria-label", `Trạng thái: ${word(phase)}`);
        for (const [value, text] of Object.entries(STATES)) choice.add(new Option(text, value));
        choice.value = said.state;
        choice.addEventListener("change", () => edit("set_phase", { phase, state: choice.value }));
        cell.append(choice);
      }
      row.append(cell);
      return row;
    }),
  );

  const { contact, deepest_knee_bend: deepest } = state.draft;
  const row = (title, said, mark, buttons) => {
    const line = make("div", "");
    line.className = "row";
    line.append(make("strong", `${title}:`), make("span", said));
    if (mark) line.append(make("button", "Tới khung đó", () => stepTo(mark.frame)));
    for (const [text, action] of buttons) line.append(make("button", text, action));
    return line;
  };
  const contactText = { unlabelled: "Chưa đánh giá", not_visible: "Không thấy lúc chạm" }[contact.state];
  $("moments").replaceChildren(
    row("Chạm bóng", contactText || markText(contact.mark), contact.mark, [
      ["Đặt ở đây", () => markHere("set_contact", { state: "marked" })],
      ["Không thấy", () => edit("set_contact", { state: "not_visible" })],
      ["Bỏ", () => edit("set_contact", { state: "unlabelled" })],
    ]),
    row("Gập gối sâu nhất", deepest ? markText(deepest) : "Chưa đánh giá", deepest, [
      ["Đặt ở đây", () => markHere("set_deepest_knee_bend")],
      ["Bỏ", () => edit("set_deepest_knee_bend", { frame: null })],
    ]),
  );
}

function fill(id, lines, empty) {
  $(id).replaceChildren(...(lines.length ? lines : [make("li", empty)]));
}

function renderPoints() {
  const spots = Object.entries(pointsHere()).map(([name, spot]) => {
    const text = spot.not_visible ? "không thấy" : `đã đặt, ± ${number(spot.uncertainty_px, 1)} px`;
    return make("li", `${word(name)}: ${text}`);
  });
  fill("points", spots, "Chưa có điểm.");
  const here = state.angles.filter((angle) => angle.frame_index === frame);
  const lines = here.map((angle) => {
    const value =
      angle.degrees === null
        ? `chưa có số (${word(angle.reason)})`
        : `${number(angle.degrees, 1)}° ± ${number(angle.uncertainty_degrees, 1)}°`;
    return make("li", `${word(angle.metric_id)}: ${value}`);
  });
  fill("angles", lines, "Chưa có góc.");
}

function renderCovers() {
  const lines = state.draft.occlusions.map(([first, last]) => {
    const line = make("li", `${at(first)} đến ${at(last)} `);
    line.append(make("button", "Xóa", () => edit("remove_occlusion", { first, last })));
    return line;
  });
  if (coverFrom !== null) lines.push(make("li", `Bắt đầu ở ${at(coverFrom)}, chưa chọn kết thúc.`));
  fill("covers", lines, "Chưa có đoạn nào.");
}

function render() {
  const here = frames()[frame];
  const time = here.pts_ms === null ? "không có thời gian" : `${number(here.pts_ms, 0)} ms từ khung đầu`;
  const source = here.source_pts_ms === null ? "không có" : `${number(here.source_pts_ms, 0)} ms`;
  $("where").textContent = `Khung ${frame} / ${frames().length - 1} · ${time} · PTS trong file: ${source}`;
  $("seek").value = frame;
  $("play").textContent = playing === null ? "Phát" : "Dừng";
  draw();
  if (playing !== null) return; // the panel waits, so playing stays smooth
  $("undo").disabled = state.can_undo === 0;
  $("action").value = state.draft.action;
  $("side").value = state.draft.kicking_side ?? "";
  if (document.activeElement !== $("note")) $("note").value = state.draft.note;
  renderPhases();
  renderPoints();
  renderCovers();
  const lines = state.problems.map(({ code, where }) =>
    make("li", `${word(where.replace("phase:", ""))}: ${word(code)}`),
  );
  fill("problems", lines, "Không có lỗi.");
}

function key(event) {
  if (event.target.closest("textarea, select, input:not([type=range])")) return;
  const landmark = $("landmark").value;
  const actions = {
    ArrowLeft: () => stepTo(frame - (event.shiftKey ? 10 : 1)),
    ArrowRight: () => stepTo(frame + (event.shiftKey ? 10 : 1)),
    " ": play,
    0: () => (wholeView(), draw()),
    n: () => edit("mark_not_visible", { frame, landmark }),
    Delete: () => edit("remove_point", { frame, landmark }),
  };
  const undo = (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z";
  const plain = !event.ctrlKey && !event.metaKey && !event.altKey;
  const action = undo ? () => send("undo") : plain && actions[event.key.length === 1 ? event.key.toLowerCase() : event.key];
  if (!action) return;
  event.preventDefault();
  action();
}

function listen() {
  const click = (id, action) => $(id).addEventListener("click", action);
  click("back", () => stepTo(frame - 1));
  click("next", () => stepTo(frame + 1));
  click("play", play);
  click("whole", () => (wholeView(), draw()));
  click("undo", () => send("undo"));
  click("export", () => send("export"));
  click("hidden", () => edit("mark_not_visible", { frame, landmark: $("landmark").value }));
  click("remove", () => edit("remove_point", { frame, landmark: $("landmark").value }));
  click("cover-from", () => ((coverFrom = frame), render()));
  click("cover-to", async () => {
    if (coverFrom === null) return say("Chọn khung bắt đầu trước.", true);
    if (await edit("add_occlusion", { first: coverFrom, last: frame })) coverFrom = null;
    renderCovers();
  });
  $("seek").addEventListener("input", (event) => stepTo(Number(event.target.value)));
  $("landmark").addEventListener("change", render);
  $("action").addEventListener("change", (event) => edit("set_action", { value: event.target.value }));
  $("side").addEventListener("change", (event) => edit("set_kicking_side", { value: event.target.value || null }));
  $("note").addEventListener("change", (event) => edit("set_note", { text: event.target.value }));
  $("overlay").addEventListener("pointerdown", press);
  $("overlay").addEventListener("pointermove", move);
  $("overlay").addEventListener("pointerup", release);
  $("overlay").addEventListener("pointercancel", () => (drag = null));
  $("stage").addEventListener("wheel", zoom, { passive: false });
  document.addEventListener("keydown", key);
  new ResizeObserver(draw).observe($("stage"));
}

async function start() {
  state = await (await fetch("state")).json();
  const { clip, item, draft, vocabulary } = state;
  pictures = clip.frames.map((_, index) => {
    const picture = new Image();
    picture.addEventListener("load", () => index === frame && draw());
    picture.addEventListener("error", () => say(`Không tải được khung ${index}. Tải lại trang.`, true));
    picture.src = `frames/${index}`;
    return picture;
  });
  wholeView();
  $("seek").max = clip.frames.length - 1;
  $("annotator").textContent = draft.annotator;
  for (const action of vocabulary.actions) $("action").add(new Option(word(action), action));
  for (const name of vocabulary.landmarks) $("landmark").add(new Option(word(name), name));
  $("about").textContent =
    `${clip.fixture_id} · ${clip.width}×${clip.height} · xoay ${clip.rotation_degrees}° · ` +
    `${clip.variable_frame_rate ? "tốc độ khung thay đổi" : "tốc độ khung đều"} · ${item.license.name}`;
  listen();
  render();
}

start().catch(() => say("Không mở được clip. Chạy lại lệnh chuẩn bị.", true));
