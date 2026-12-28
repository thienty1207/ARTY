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
  // the performer: why there is no box, and what is asked about a box
  hidden: "Bị che hết",
  outside: "Ra khỏi hình",
  occluded: "Có phần cơ thể bị che?",
  truncated: "Có phần cơ thể ngoài hình?",
  overlapped: "Có người khác trong khung này?",
  // problems
  action_not_stated: "Chọn clip có hành động gì.",
  marks_without_one_kick: "Mốc chỉ dùng khi clip có đúng một cú sút.",
  phase_without_boundary: "Giai đoạn này chưa có mốc nào.",
  phase_overlap: "Mốc bị chồng hoặc sai thứ tự.",
  contact_before_swing: "Chạm bóng đang nằm trước lúc vung chân.",
  contact_without_swing: "Đã chọn không có vung chân nên mục này phải để trống.",
  contact_after_swing: "Chạm bóng nằm hẳn sau lúc vung chân. Sửa mốc, hoặc ghi lý do ở Ghi chú.",
  performer_question_open: "Còn câu hỏi chưa trả lời.",
  performer_truncated_inside: "Đã chọn có phần cơ thể ngoài hình, nhưng khung cách mọi mép ảnh hơn sai số. Sửa khung, sai số hoặc câu trả lời.",
  nothing_labelled: "Chưa có nhãn nào để xuất.",
  // refused edits
  unknown_edit: "Thao tác không hợp lệ.",
  invalid_frame: "Khung hình không hợp lệ.",
  frame_without_time: "Khung này không có thời gian nên không đặt được mốc. Chọn khung bên cạnh.",
  invalid_uncertainty: "Sai số phải ít nhất bằng một khung hình, hoặc 0,5 px với điểm khớp và khung người.",
  unknown_landmark: "Điểm khớp không hợp lệ.",
  outside_picture: "Bấm hoặc kéo bên trong khung hình.",
  box_too_small: "Khung người hẹp hơn một điểm ảnh. Vẽ lại, phóng to nếu người ở xa.",
  invalid_value: "Giá trị không hợp lệ, hoặc hai đoạn bị che chồng nhau.",
  nothing_there: "Ở đây chưa có gì để sửa hoặc xóa.",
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
const NOT_SEEN = { hidden: WORDS.hidden, outside: WORDS.outside, unknown: "Không xác định được" };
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
let boxes = false; // what a press on the picture is for: the performer's box, or a landmark
let boxError = 4; // px, of the next new box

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
  const end = files.dataset
    ? ""
    : " Chưa có file cho bộ đánh giá vì nhãn này không có mốc, góc hay người thực hiện.";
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

// Picture, points and box: the visible part is centred and as large as it fits, on both layers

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
  drawBox(overlay, dots / scale);
}

const pointsHere = () => state.draft.points[String(frame)] || {};

// CSS pixels on both sides: the pointer and the stage are measured in them and only their ratio
// counts, so devicePixelRatio does not enter. It only sets how finely draw() paints; the canvas is a
// whole number of device pixels, so the picture may be painted up to half of one aside.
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

// The performer's box

const performerAt = (index) => state.draft.performer[String(index)];

function svg(tag, attributes, ...classes) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.classList.add(...classes);
  return node;
}

// What a drag looks like until the server has worked out the box. The rules are those of
// geometry.py; nothing of this is sent.
function draggedBox(box) {
  const { handle, from, to, stage } = drag;
  const { width, height } = state.clip;
  const scale = Math.min(stage.width / view.width, stage.height / view.height);
  const limit = (value, low, high) => Math.max(low, Math.min(high, value));
  const [right, bottom] = [view.x + view.width, view.y + view.height];
  const x = (at) => view.x + (at.x - (stage.width - view.width * scale) / 2) / scale;
  const y = (at) => view.y + (at.y - (stage.height - view.height * scale) / 2) / scale;
  let sides;
  if (handle === "new") {
    sides = [limit(x(from), view.x, right), limit(y(from), view.y, bottom)];
    sides.push(limit(x(to), view.x, right), limit(y(to), view.y, bottom));
  } else if (handle === "move") {
    const across = limit(limit(x(to), view.x, right) - x(from), -box.left, width - box.right);
    const down = limit(limit(y(to), view.y, bottom) - y(from), -box.top, height - box.bottom);
    sides = [box.left + across, box.top + down, box.right + across, box.bottom + down];
  } else {
    const pull = (letter, edge, way, low, high) =>
      handle.includes(letter) ? limit(edge + way, Math.min(low, edge), Math.max(high, edge)) : edge;
    const [dx, dy] = [(to.x - from.x) / scale, (to.y - from.y) / scale];
    sides = [pull("w", box.left, dx, view.x, right), pull("n", box.top, dy, view.y, bottom)];
    sides.push(pull("e", box.right, dx, view.x, right), pull("s", box.bottom, dy, view.y, bottom));
  }
  const [a, b, c, d] = sides;
  return { left: Math.min(a, c), top: Math.min(b, d), right: Math.max(a, c), bottom: Math.max(b, d) };
}

function drawBox(overlay, pixel) {
  overlay.classList.toggle("performer", boxes);
  const { width, height } = state.clip;
  const stored = (performerAt(frame) || {}).box;
  const moving = drag !== null && Boolean(drag.to);
  let box = stored && {
    left: stored.left * width,
    top: stored.top * height,
    right: stored.right * width,
    bottom: stored.bottom * height,
  };
  if (moving) box = draggedBox(box);
  if (!box) return;
  const { left, top, right, bottom } = box;
  // Cut at the visible part, as the picture is, so that nothing of it lies on the bars.
  const part = svg("svg", { ...view, viewBox: `${view.x} ${view.y} ${view.width} ${view.height}` }, "part");
  const area = { x: left, y: top, width: right - left, height: bottom - top };
  part.append(svg("rect", area, "box"));
  part.lastChild.classList.toggle("moving", moving);
  overlay.append(part);
  if (!boxes || moving) return;
  const hold = (parent, tag, attributes, handle) => {
    const node = svg(tag, attributes, "hold", handle);
    node.dataset.handle = handle;
    parent.append(node);
  };
  hold(part, "rect", area, "move");
  hold(part, "line", { x1: left, x2: right, y1: top, y2: top }, "n");
  hold(part, "line", { x1: left, x2: right, y1: bottom, y2: bottom }, "s");
  hold(part, "line", { x1: left, x2: left, y1: top, y2: bottom }, "w");
  hold(part, "line", { x1: right, x2: right, y1: top, y2: bottom }, "e");
  const [middle, centre] = [(left + right) / 2, (top + bottom) / 2];
  const spots = { n: [middle, top], s: [middle, bottom], w: [left, centre], e: [right, centre] };
  Object.assign(spots, { nw: [left, top], ne: [right, top], sw: [left, bottom], se: [right, bottom] });
  const slack = pixel / 100; // the edge of the picture is still in sight after rounding
  for (const [handle, [x, y]] of Object.entries(spots)) {
    if (x < view.x - slack || x > view.x + view.width + slack) continue;
    if (y < view.y - slack || y > view.y + view.height + slack) continue;
    const side = "ns".includes(handle) ? right - left : bottom - top;
    if (handle.length === 1 && side < 40 * pixel) continue; // no room; the line can be held
    const square = (size) => ({ x: x - size / 2, y: y - size / 2, width: size, height: size });
    overlay.append(svg("rect", square(8 * pixel), "handle"));
    hold(overlay, "rect", square(16 * pixel), handle);
  }
}

function endDrag() {
  drag = null;
  draw();
}

function setMode(performer) {
  boxes = performer;
  drag = null;
  render();
}

function isDone(mark) {
  if (!mark) return false;
  return mark.state !== "visible" || state.vocabulary.performer_questions.every((name) => mark[name] !== null);
}

function performerText(mark) {
  if (!mark) return "chưa đánh dấu";
  if (mark.state !== "visible") return `xong, ${NOT_SEEN[mark.state].toLowerCase()}`;
  return isDone(mark) ? "xong, có khung người" : "có khung người, còn câu hỏi";
}

function answerNo() {
  for (const question of state.vocabulary.performer_questions) {
    edit("answer_performer", { frame, question, value: false });
  }
}

function nextOpen() {
  const open = state.suggested_frames.filter((index) => !isDone(performerAt(index)));
  if (open.length) stepTo(open.find((index) => index > frame) ?? open[0]);
  else say("Các khung gợi ý đã xong.");
}

// Made once, so that the keyboard keeps its place on a button while the answers change
function makePerformerButtons() {
  const keys = { hidden: "C", outside: "R", unknown: "K" };
  for (const value of state.vocabulary.performer_states) {
    const button = make("button", NOT_SEEN[value], () => edit("set_performer", { frame, state: value }));
    button.title = `Phím ${keys[value]}`;
    button.dataset.state = value;
    $("performer-states").append(button);
  }
  state.vocabulary.performer_questions.forEach((question, index) => {
    const line = make("div", "");
    line.className = "row";
    line.setAttribute("role", "group");
    line.setAttribute("aria-label", word(question));
    line.append(make("span", word(question)));
    line.firstChild.className = "question";
    for (const [text, value] of [["Có", true], ["Không", false]]) {
      const button = make("button", text, () => edit("answer_performer", { frame, question, value }));
      button.title = `Phím ${index + 1} đổi câu trả lời`;
      button.dataset.question = question;
      button.dataset.value = value;
      line.append(button);
    }
    $("performer-questions").append(line);
  });
}

function renderPerformer() {
  const mark = performerAt(frame);
  const seen = Boolean(mark) && mark.state === "visible";
  const pressed = (button, on) => button.setAttribute("aria-pressed", on);
  pressed($("mode-points"), !boxes);
  pressed($("mode-performer"), boxes);
  for (const id of ["help-performer", "performer-part"]) document.getElementById(id).hidden = !boxes;
  for (const id of ["help-points", "points-part"]) document.getElementById(id).hidden = boxes;
  $("performer-said").textContent = `Khung ${frame}: ${performerText(mark)}.`;
  for (const button of $("performer-states").children) {
    pressed(button, Boolean(mark) && mark.state === button.dataset.state);
  }
  for (const button of $("performer-questions").querySelectorAll("button")) {
    button.disabled = !seen;
    pressed(button, seen && String(mark[button.dataset.question]) === button.dataset.value);
  }
  $("performer-none").disabled = !seen;
  $("performer-remove").disabled = !mark;
  const error = $("performer-error");
  if (document.activeElement !== error) error.value = seen ? mark.uncertainty_px : boxError;

  const suggested = state.suggested_frames;
  const line = (index) => {
    const item = make("li", `${at(index)}: ${performerText(performerAt(index))} `);
    if (index === frame) item.setAttribute("aria-current", "true");
    else item.append(make("button", "Tới khung đó", () => stepTo(index)));
    return item;
  };
  const done = suggested.filter((index) => isDone(performerAt(index)));
  $("suggested-title").textContent = `Khung gợi ý: xong ${done.length} / ${suggested.length}`;
  fill("suggested", suggested.map(line), "Clip không có khung nào có thời gian.");
  const marked = Object.keys(state.draft.performer).map(Number);
  const others = marked.filter((index) => !suggested.includes(index)).sort((a, b) => a - b);
  fill("marked", others.map(line), "Không có.");
}

function problemLine({ code, where }) {
  const [part, index] = where.split(":");
  if (part !== "performer") return make("li", `${word(where.replace("phase:", ""))}: ${word(code)}`);
  const line = make("li", `Người thực hiện, ${at(Number(index))}: ${word(code)} `);
  line.append(make("button", "Tới khung đó", () => (stepTo(Number(index)), setMode(true))));
  return line;
}

function zoom(event) {
  event.preventDefault();
  if (drag && drag.handle) return; // the drag is about the part that was visible when it began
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
  if (drag && drag.sent) return;
  $("overlay").setPointerCapture(event.pointerId);
  if (boxes && !event.shiftKey) {
    const { x, y, width, height } = inStage(event);
    drag = { handle: event.target.dataset.handle || "new", from: { x, y }, stage: { width, height } };
    return;
  }
  const name = event.target.dataset && event.target.dataset.name;
  if (!event.shiftKey && name) $("landmark").value = name;
  drag = { x: event.clientX, y: event.clientY, view, pan: event.shiftKey, name };
  render();
}

function move(event) {
  if (drag && drag.handle) {
    const { x, y } = inStage(event);
    // After 3 px it is a drag, not a click, and stays one on its way back.
    if (drag.sent || (!drag.to && Math.hypot(x - drag.from.x, y - drag.from.y) <= 3)) return;
    drag.to = { x, y };
    draw();
    return;
  }
  if (!drag || !drag.pan) return;
  const at = inStage(event);
  const scale = Math.min(at.width / view.width, at.height / view.height);
  const { x, y, width } = drag.view;
  moveView(x - (event.clientX - drag.x) / scale, y - (event.clientY - drag.y) / scale, width);
}

async function release(event) {
  if (!drag || drag.sent) return;
  if (drag.handle) {
    move(event);
    if (drag.to) {
      drag.sent = true; // stays on the screen until the answer takes its place
      const { handle, from, to, stage } = drag;
      const uncertainty_px = Number($("performer-error").value);
      await edit("drag_performer", { frame, handle, from, to, stage, view, uncertainty_px });
    }
    return endDrag();
  }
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
  renderPerformer();
  renderCovers();
  fill("problems", state.problems.map(problemLine), "Không có lỗi.");
}

function performerKeys() {
  const set = (value) => () => edit("set_performer", { frame, state: value });
  const turn = (index) => () => {
    const question = state.vocabulary.performer_questions[index];
    edit("answer_performer", { frame, question, value: !(performerAt(frame) || {})[question] });
  };
  return {
    c: set("hidden"),
    r: set("outside"),
    k: set("unknown"),
    1: turn(0),
    2: turn(1),
    3: turn(2),
    t: answerNo,
    g: nextOpen,
    Delete: () => edit("remove_performer", { frame }),
  };
}

function key(event) {
  if (event.target.closest("textarea, select, input:not([type=range])")) return;
  if (drag && drag.handle) {
    event.preventDefault(); // the frame stays the one the drag is about
    if (event.key === "Escape" && !drag.sent) endDrag();
    return;
  }
  const landmark = $("landmark").value;
  const pointKeys = {
    n: () => edit("mark_not_visible", { frame, landmark }),
    Delete: () => edit("remove_point", { frame, landmark }),
  };
  const actions = {
    ArrowLeft: () => stepTo(frame - (event.shiftKey ? 10 : 1)),
    ArrowRight: () => stepTo(frame + (event.shiftKey ? 10 : 1)),
    " ": play,
    0: () => (wholeView(), draw()),
    p: () => setMode(!boxes),
    ...(boxes ? performerKeys() : pointKeys),
  };
  const undo = (event.ctrlKey || event.metaKey) && !event.shiftKey && !event.altKey && event.key.toLowerCase() === "z";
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
  click("mode-points", () => setMode(false));
  click("mode-performer", () => setMode(true));
  click("performer-none", answerNo);
  click("performer-remove", () => edit("remove_performer", { frame }));
  $("performer-error").addEventListener("change", (event) => {
    boxError = Number(event.target.value);
    const { box } = performerAt(frame) || {};
    if (box) edit("set_performer_box", { frame, ...box, uncertainty_px: boxError });
  });
  $("seek").addEventListener("input", (event) => stepTo(Number(event.target.value)));
  $("landmark").addEventListener("change", render);
  $("action").addEventListener("change", (event) => edit("set_action", { value: event.target.value }));
  $("side").addEventListener("change", (event) => edit("set_kicking_side", { value: event.target.value || null }));
  $("note").addEventListener("change", (event) => edit("set_note", { text: event.target.value }));
  $("overlay").addEventListener("pointerdown", press);
  $("overlay").addEventListener("pointermove", move);
  $("overlay").addEventListener("pointerup", release);
  $("overlay").addEventListener("pointercancel", endDrag);
  $("stage").addEventListener("wheel", zoom, { passive: false });
  document.addEventListener("keydown", key);
  new ResizeObserver(endDrag).observe($("stage")); // a drag is about one size of the stage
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
  makePerformerButtons();
  listen();
  render();
}

start().catch(() => say("Không mở được clip. Chạy lại lệnh chuẩn bị.", true));
