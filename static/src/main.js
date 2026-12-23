const $ = (s, root = document) => root.querySelector(s);
$("#menu")?.addEventListener("click", () =>
  document.body.classList.toggle("toggle"),
);
$("#branch")?.addEventListener("change", (e) =>
  location.assign("/?branch=" + e.target.value),
);
document
  .querySelectorAll(".print")
  .forEach((el) => (el.onclick = () => window.print()));

if ($("#catalog")) {
  const catalog = JSON.parse($("#catalog").textContent);
  const lines = $("#lines");
  const count = $("#id_form-TOTAL_FORMS");
  const money = (n) => n.toLocaleString("en-UG");
  const sale = $(".editor").dataset.page === "sale";
  const input = (row, name) => $(`[name$="-${name}"]`, row);
  function update(reprice = false) {
    let sum = 0;
    for (const row of lines.children) {
      const product = catalog[$("select", row).value];
      const price = input(row, "price");
      const units =
        Number(input(row, "quantity").value) *
        (input(row, "packs")?.checked ? product?.pack || 1 : 1);
      if (sale && reprice && product && (reprice === true || reprice === row)) {
        price.value =
          product.special[$("#id_party").value] ??
          ($("#id_wholesale").checked ? product.wholesale : product.price);
      }
      const total = Math.floor(
        (Math.round(units * 100) * Number(price?.value || 0)) / 100,
      );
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
    lines.insertAdjacentHTML(
      "beforeend",
      $("#empty").innerHTML.replaceAll("__prefix__", count.value++),
    );
    return lines.lastElementChild;
  }
  $("#add").onclick = append;
  lines.onclick = (e) => {
    if (!e.target.matches(".remove")) return;
    e.target.closest(".line").remove();
    count.value = lines.children.length;
    if (!lines.children.length) append();
    Array.from(lines.children).forEach((row, i) =>
      row.querySelectorAll("[id],[for],[name]").forEach((el) => {
        for (const k of ["id", "for", "name"])
          if (el.hasAttribute(k))
            el.setAttribute(
              k,
              el.getAttribute(k).replace(/form-\d+-/, "form-" + i + "-"),
            );
      }),
    );
    update();
  };
  $(".editor").oninput = (e) =>
    update(
      e.target.matches("#id_party,#id_wholesale") ||
        (e.target.matches("select") && e.target.closest(".line")),
    );
  $("#scan").onkeydown = (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    const code = e.target.value.trim();
    const id = Object.keys(catalog).find(
      (k) =>
        code &&
        (catalog[k].barcode === code || catalog[k].devices?.includes(code)),
    );
    $("#scan-status").textContent = id ? "" : "No matching stock";
    if (!id) return;
    const row =
      Array.from(lines.children).find((r) => !$("select", r).value) || append();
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
