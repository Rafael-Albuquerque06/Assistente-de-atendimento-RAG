const CHAVE_SESSAO = "aurora.sessao";

const estado = {
  sessao: localStorage.getItem(CHAVE_SESSAO) || crypto.randomUUID(),
  ocupado: false,
};

localStorage.setItem(CHAVE_SESSAO, estado.sessao);

const mensagens = document.querySelector("#mensagens");
const exemplos = document.querySelector("#exemplos");
const form = document.querySelector("#form");
const campo = document.querySelector("#texto");
const botao = document.querySelector("#enviar");
const nova = document.querySelector("#nova");

function rolarParaFim() {
  mensagens.scrollTop = mensagens.scrollHeight;
}

function adicionarMensagem(papel, texto, fontes = []) {
  const balao = document.createElement("div");
  balao.className = `mensagem ${papel}`;
  balao.textContent = texto;

  if (fontes.length) {
    const rodape = document.createElement("span");
    rodape.className = "fontes";
    rodape.textContent = `Fontes: ${fontes.join(" · ")}`;
    balao.append(rodape);
  }

  mensagens.append(balao);
  exemplos.hidden = true;
  rolarParaFim();
  return balao;
}

function mostrarDigitando() {
  const balao = document.createElement("div");
  balao.className = "digitando";
  balao.setAttribute("aria-label", "Aurora está digitando");
  balao.innerHTML = "<span></span><span></span><span></span>";
  mensagens.append(balao);
  rolarParaFim();
  return balao;
}

function travar(ocupado) {
  estado.ocupado = ocupado;
  botao.disabled = ocupado;
  campo.disabled = ocupado;
  if (!ocupado) {
    campo.focus();
  }
}

function ajustarAltura() {
  campo.style.height = "auto";
  campo.style.height = `${Math.min(campo.scrollHeight, 120)}px`;
}

async function enviar(texto) {
  const limpo = texto.trim();
  if (!limpo || estado.ocupado) return;

  adicionarMensagem("cliente", limpo);
  campo.value = "";
  ajustarAltura();
  travar(true);
  const digitando = mostrarDigitando();

  try {
    const resposta = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sessao: estado.sessao, texto: limpo }),
    });

    if (!resposta.ok) {
      throw new Error(`HTTP ${resposta.status}`);
    }

    const dados = await resposta.json();
    digitando.remove();
    adicionarMensagem("aurora", dados.resposta, dados.fontes || []);
  } catch (erro) {
    digitando.remove();
    adicionarMensagem(
      "aurora",
      "Não consegui responder agora. Tente de novo em instantes ou abra um chamado pelo atendimento.",
    );
    console.error(erro);
  } finally {
    travar(false);
  }
}

async function carregarHistorico() {
  try {
    const resposta = await fetch(`/sessoes/${encodeURIComponent(estado.sessao)}/historico`);
    if (!resposta.ok) return;
    const historico = await resposta.json();
    if (!historico.length) return;

    exemplos.hidden = true;
    for (const item of historico) {
      adicionarMensagem(item.papel === "cliente" ? "cliente" : "aurora", item.texto);
    }
  } catch (erro) {
    console.error(erro);
  }
}

form.addEventListener("submit", (evento) => {
  evento.preventDefault();
  enviar(campo.value);
});

campo.addEventListener("input", ajustarAltura);

campo.addEventListener("keydown", (evento) => {
  if (evento.key === "Enter" && !evento.shiftKey) {
    evento.preventDefault();
    enviar(campo.value);
  }
});

for (const chip of document.querySelectorAll(".chip")) {
  chip.addEventListener("click", () => enviar(chip.dataset.texto || ""));
}

nova.addEventListener("click", async () => {
  if (estado.ocupado) return;
  try {
    await fetch(`/sessoes/${encodeURIComponent(estado.sessao)}`, { method: "DELETE" });
  } catch (erro) {
    console.error(erro);
  }

  estado.sessao = crypto.randomUUID();
  localStorage.setItem(CHAVE_SESSAO, estado.sessao);
  mensagens.replaceChildren();
  exemplos.hidden = false;
  adicionarMensagem("sistema", "Nova conversa iniciada.");
  campo.focus();
});

carregarHistorico();
campo.focus();
