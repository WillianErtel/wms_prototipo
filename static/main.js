// static/main.js
// Compatível com data-lookup="produto"/"endereco" (seu padrão)
// e também com data-open="product-picker"/"address-picker" (fallback)

const $ = (s, r = document) => r.querySelector(s);

async function fetchJSON(url, method = "GET", body = null) {
  const opt = { method, headers: {} };
  if (body && method !== "GET") {
    opt.headers["Content-Type"] = "application/json";
    opt.body = JSON.stringify(body);
  }
  const resp = await fetch(url, opt);
  try { return await resp.json(); } catch { return []; }
}

function getElByTargetAttr(sel) {
  if (!sel) return null;
  return sel.startsWith("#") || sel.startsWith(".")
    ? document.querySelector(sel)
    : document.getElementById(sel);
}

/* ========== PRODUTO PICKER (usa #modalProdutos da página atual) ========== */
let PROD_MODAL, PROD_TBODY, PROD_FILTRO;

function ensureProdutoModal() {
  // O seu consulta_produto.html declara um modal com id="modalProdutos"
  const modal = $("#modalProdutos");
  if (!modal) return false;
  PROD_MODAL  = new bootstrap.Modal(modal);
  PROD_TBODY  = $("#tblProdutos tbody");
  PROD_FILTRO = $("#filtroProduto");
  return true;
}

async function carregarProdutos(q, targetSel) {
  const data = await fetchJSON("/produtos" + (q ? ("?q=" + encodeURIComponent(q)) : ""));
  PROD_TBODY.innerHTML = "";
  (data || []).forEach(p => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${p.codigo}</td>
      <td>${p.nome || ""}</td>
      <td>${p.categoria || ""}</td>
      <td class="text-end"><button class="btn btn-sm btn-primary">Escolher</button></td>`;
    tr.querySelector("button").addEventListener("click", () => {
      const tgt = getElByTargetAttr(targetSel);
      if (tgt) tgt.value = p.codigo;
      PROD_MODAL.hide();
    });
    PROD_TBODY.appendChild(tr);
  });
}

function abrirProdutoPicker(targetSel) {
  if (!ensureProdutoModal()) {
    alert("Modal de produtos (#modalProdutos) não está presente nesta página.");
    return;
  }
  PROD_FILTRO.value = "";
  PROD_FILTRO.oninput = () => carregarProdutos(PROD_FILTRO.value.trim(), targetSel);
  carregarProdutos("", targetSel).then(() => PROD_MODAL.show());
}

/* ========== ENDEREÇO PICKER (usa modal global #modalEnderecos, no base.html) ========== */
let END_MODAL, END_TBODY, END_FILTRO, END_HINT;

function ensureEnderecoModal() {
  const modal = $("#modalEnderecos");
  if (!modal) return false;
  END_MODAL = new bootstrap.Modal(modal);
  END_TBODY = $("#tblEnderecos tbody");
  END_FILTRO = $("#filtroEndereco");
  END_HINT = $("#hintEndereco");
  return true;
}

async function abrirEnderecoPicker({ targetSel, productInputSel, mode }) {
  if (!ensureEnderecoModal()) {
    alert("Modal de endereços (#modalEnderecos) não está no layout (base.html).");
    return;
  }

  const prodCode = productInputSel ? (getElByTargetAttr(productInputSel)?.value || "").trim() : "";

  if (mode === "por-produto") {
    END_HINT.textContent = prodCode
      ? `Endereços com saldo do produto ${prodCode}.`
      : "Produto não informado — exibindo todos os endereços.";
  } else if (mode === "livres") {
    END_HINT.textContent = "Endereços livres (sem saldo).";
  } else {
    END_HINT.textContent = "Todos os endereços.";
  }

  let lista = [];
  if (mode === "por-produto" && prodCode) {
    lista = await fetchJSON("/enderecos/por-produto?produto_codigo=" + encodeURIComponent(prodCode));
  } else {
    lista = await fetchJSON("/enderecos/todos");
    if (mode === "livres") lista = (lista || []).filter(e => (e.quantidade || 0) === 0);
  }

  END_TBODY.innerHTML = "";
  (lista || []).forEach(e => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${e.codigo}</td><td>${e.zona}</td><td>${e.corredor}</td><td>${e.coluna}</td><td>${e.nivel}</td>
      <td class="text-end">${e.quantidade ?? 0}</td>
      <td class="text-end"><button class="btn btn-sm btn-primary">Escolher</button></td>`;
    tr.querySelector("button").addEventListener("click", () => {
      const tgt = getElByTargetAttr(targetSel);
      if (tgt) tgt.value = e.codigo;
      END_MODAL.hide();
    });
    END_TBODY.appendChild(tr);
  });

  if (END_FILTRO) {
    END_FILTRO.value = "";
    END_FILTRO.oninput = () => {
      const t = END_FILTRO.value.toLowerCase();
      document.querySelectorAll("#tblEnderecos tbody tr").forEach(tr => {
        tr.style.display = tr.textContent.toLowerCase().includes(t) ? "" : "none";
      });
    };
  }

  END_MODAL.show();
}

/* ========== LISTENERS (compatível com seus data-lookup=...) ========== */
function wirePickers() {
  // Produto
  document.querySelectorAll('[data-lookup="produto"], [data-open="product-picker"]').forEach(btn => {
    btn.addEventListener("click", () => {
      const targetSel = btn.dataset.target || btn.dataset.targetSel || "";
      abrirProdutoPicker(targetSel);
    });
  });

  // Endereço
  document.querySelectorAll('[data-lookup="endereco"], [data-open="address-picker"]').forEach(btn => {
    btn.addEventListener("click", () => {
      abrirEnderecoPicker({
        targetSel: btn.dataset.target || btn.dataset.targetSel || "",
        productInputSel: btn.dataset.prodInput || btn.dataset.product || "",
        mode: btn.dataset.mode || (btn.dataset.prodInput ? "por-produto" : "todos")
      });
    });
  });
}

document.addEventListener("DOMContentLoaded", wirePickers);
