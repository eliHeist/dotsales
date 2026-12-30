const $ = (s, root = document) => root.querySelector(s);
const menu = $("#menu");
const profile = $(".profile");
const navigation = $("#navigation");

if (menu) {
  const mobile = matchMedia("(max-width: 850px)");
  const drawerOpen = () => mobile.matches && document.body.classList.contains("toggle");
  function toggleNavigation(toggled) {
    document.body.classList.toggle("toggle", toggled);
    const expanded = toggled === mobile.matches;
    menu.setAttribute("aria-expanded", String(expanded));
    navigation.inert = !expanded;
  }
  function dismissOutside(event) {
    if (!profile.contains(event.target)) profile.open = false;
    if (navigation.contains(event.target) || menu.contains(event.target)) return;
    if (drawerOpen()) toggleNavigation(false);
    if (!mobile.matches) {
      // Return a temporarily expanded group to the current page.
      const current = $("[aria-current]", navigation)?.closest("details");
      const expanded = $("details[open]", navigation);
      if (expanded && expanded !== current) {
        expanded.open = false;
        if (current) current.open = true;
      }
    }
  }
  toggleNavigation(false);
  mobile.addEventListener("change", () => toggleNavigation(false));
  menu.addEventListener("click", () => {
    toggleNavigation(!document.body.classList.contains("toggle"));
    if (drawerOpen()) {
      const selected = $("details[open] [aria-current]", navigation);
      (selected || $("details[open] summary", navigation) || $("summary", navigation)).focus();
    }
  });
  document.addEventListener("click", dismissOutside);
  document.addEventListener("focusin", dismissOutside);
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    if (profile.open) {
      profile.open = false;
      $("summary", profile).focus();
    } else if (drawerOpen()) {
      toggleNavigation(false);
      menu.focus();
    } else if (navigation.contains(document.activeElement)) {
      const group = document.activeElement.closest("details");
      if (group) {
        group.open = false;
        $("summary", group).focus();
      }
    }
  });
  window.addEventListener("pageshow", () => {
    profile.open = false;
    if (drawerOpen()) toggleNavigation(false);
  });
}

const editor = $(".editor");
editor?.addEventListener("input", () => { editor.dataset.dirty = "true"; });
$("#branch")?.addEventListener("change", (event) => {
  const select = event.target;
  if (editor?.dataset.dirty && !confirm("Discard unsaved changes and switch branches?")) {
    select.value = $("option[selected]", select).value;
    return;
  }
  const path = $(".receipt") ? "/" : location.pathname;
  location.assign(path + "?branch=" + encodeURIComponent(select.value));
});
const dates = $(".filters");
if (dates) {
  const { start, end } = dates.elements;
  const validateRange = () => {
    end.setCustomValidity(start.value && end.value && start.value > end.value
      ? "Choose an end date on or after the start date." : "");
  };
  dates.addEventListener("input", validateRange);
  validateRange();
}
document
  .querySelectorAll(".print")
  .forEach((el) => (el.onclick = () => window.print()));

if ($("#catalog")) {
  const catalog = JSON.parse($("#catalog").textContent);
  const lines = $("#lines");
  const count = $("#id_form-TOTAL_FORMS");
  const money = (n) => n.toLocaleString("en-UG");
  const sale = editor.dataset.page === "sale";
  const add = $("#add");
  const maxLines = Number($("#id_form-MAX_NUM_FORMS").value);
  const scanStatus = $("#scan-status");
  const input = (row, name) => $(`[name$="-${name}"]`, row);
  function update(reprice = false) {
    let sum = 0;
    for (const row of lines.children) {
      const product = catalog[$("select", row).value];
      const price = input(row, "price");
      const units =
        Number(input(row, "quantity").value) *
        (input(row, "packs")?.checked ? product?.pack || 1 : 1);
      let defaultPrice = 0;
      if (sale) {
        if (product) {
          defaultPrice = product.special[$("#id_party").value] ??
            ($("#id_wholesale").checked ? product.wholesale : product.price);
        }
        if (reprice === true || reprice === row) price.value = product ? defaultPrice : "";
        price.placeholder = product ? String(defaultPrice) : "";
      }
      const total = product ? Math.floor(
        (Math.round(units * 100) * Number(price?.value || defaultPrice)) / 100,
      ) : 0;
      sum += total;
      $("output", row).textContent = product
        ? units + " " + product.unit + (price ? " · " + money(total) : "")
        : "—";
    }
    const paid =
      Number($("#id_paid")?.value || 0) + Number($("#id_split")?.value || 0);
    $("#summary").textContent = $(".line [name$='-price']")
      ? "Total UGX " +
        money(sum) +
        ($("#id_paid")
          ? paid > sum
            ? "    Change " + money(paid - sum)
            : "    Due " + money(sum - paid)
          : "")
      : "Review quantities before posting";
  }
  function append() {
    if (lines.children.length >= maxLines) {
      scanStatus.textContent = "Maximum of " + maxLines + " lines per transaction.";
      return null;
    }
    lines.insertAdjacentHTML(
      "beforeend",
      $("#empty").innerHTML.replaceAll("__prefix__", count.value++),
    );
    add.disabled = lines.children.length >= maxLines;
    return lines.lastElementChild;
  }
  add.disabled = lines.children.length >= maxLines;
  add.onclick = () => {
    const row = append();
    if (row) $("select", row).focus();
  };
  lines.onclick = (e) => {
    if (!e.target.closest(".remove")) return;
    const target = e.target.closest(".line");
    const next = target.nextElementSibling || target.previousElementSibling;
    target.remove();
    scanStatus.textContent = "";
    add.disabled = lines.children.length >= maxLines;
    editor.dataset.dirty = "true";
    count.value = lines.children.length;
    if (!lines.children.length) append();
    Array.from(lines.children).forEach((row, i) =>
      row.querySelectorAll("[id],[for],[name],[aria-describedby]").forEach((el) => {
        for (const k of ["id", "for", "name", "aria-describedby"])
          if (el.hasAttribute(k))
            el.setAttribute(
              k,
              el.getAttribute(k).replace(/form-\d+-/, "form-" + i + "-"),
            );
      }),
    );
    update();
    $("select", next || lines.firstElementChild).focus();
  };
  editor.oninput = (event) => {
    const field = event.target;
    const row = field.closest(".line");
    if (row && field.matches("select")) {
      input(row, "serials").value = "";
      if (!sale && input(row, "price")) input(row, "price").value = "";
      if (input(row, "expiry")) input(row, "expiry").value = "";
    }
    update(field.matches("#id_party,#id_wholesale") || (field.matches("select") && row));
  };
  $("#scan").onkeydown = (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    const code = e.target.value.trim();
    const id = Object.keys(catalog).find(
      (k) =>
        code &&
        (catalog[k].barcode === code || catalog[k].devices?.includes(code)),
    );
    scanStatus.textContent = id ? "" : "No matching stock";
    if (!id) return e.target.select();
    if (catalog[id].devices?.includes(code) && Array.from(lines.children).some(
      (row) => input(row, "serials").value.split(/\s+/).includes(code),
    )) {
      scanStatus.textContent = "This IMEI is already on the transaction.";
      return e.target.select();
    }
    const row =
      Array.from(lines.children).find((r) => !$("select", r).value) || append();
    if (!row) return;
    $("select", row).value = id;
    if (catalog[id].devices?.includes(code)) input(row, "serials").value = code;
    e.target.value = "";
    update(row);
  };
  update();
}

$("#size")?.addEventListener("change", (e) => {
  const url = new URL(location.href);
  url.searchParams.set("size", e.target.value);
  url.searchParams.delete("p");
  location.assign(url);
});
$(".receipt select[name=method]")?.form.addEventListener("submit", (e) => {
  if (!confirm("Return every item and reverse the outstanding balance?"))
    e.preventDefault();
});

// Keep submit button values in the POST, including the selected email action.
document.querySelectorAll("form[method=post]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (event.defaultPrevented) return;
    if (form.hasAttribute("aria-busy")) event.preventDefault();
    else form.setAttribute("aria-busy", "true");
  });
});
window.addEventListener("pageshow", () => {
  document.querySelectorAll("form[aria-busy]").forEach((form) => form.removeAttribute("aria-busy"));
});
