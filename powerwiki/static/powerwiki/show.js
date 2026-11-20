import { addCtrlKeyListener } from "./keys.js";

let lastTitleIndex = 0;

class Title {
  constructor(el) {
    this.el = el;
    el._powerwikiTitle = this;
    this.text = el.innerText;
    this.id = this.text.toLowerCase().split(" ").join("-");
    this.level = parseInt(el.tagName[1], 10);
    this.children = [];
    this.index = ++lastTitleIndex;
    el.setAttribute("id", this.id);

    this.sidebarEl = document.createElement("a");
    this.sidebarEl.href = `#${this.id}`;
    this.sidebarEl.innerText = this.text;
  }
}

class TitleSidebar {
  constructor(contentEl, sidebarEl) {
    this.contentEl = contentEl;
    this.sidebarEl = sidebarEl;
    this.generateSidebar();
    this.observe();
  }

  generateSidebar() {
    const titleEls = this.contentEl.querySelectorAll("h1, h2, h3, h4, h5, h6");
    this.titles = [];

    const stack = [{ level: 0, node: document.createElement("ul") }];

    titleEls.forEach(el => {
      const title = new Title(el);
      this.titles.push(title);

      const li = document.createElement("li");
      li.appendChild(title.sidebarEl);

      while (stack.length > 1 && stack[stack.length - 1].level >= title.level) {
        if (stack[stack.length - 1].node.children.length === 0) {
          stack[stack.length - 1].node.remove();
        }
        stack.pop();
      }

      stack[stack.length - 1].node.appendChild(li);

      const parent = { level: title.level, node: document.createElement("ul") };
      stack[stack.length - 1].node.lastElementChild.appendChild(parent.node);
      stack.push(parent);
    });

    this.sidebarEl.prepend(stack[0].node);
  }

  observe() {
    let currentSelection = null;
    let visible = [];

    const observer = new IntersectionObserver(changes => {
      changes.forEach(change => {
        const title = change.target._powerwikiTitle;
        if (!change.isIntersecting) {
          visible = visible.filter(obj => obj !== title);
          return;
        }
        visible.push(title);
      });

      if (!visible.length) return;

      const newSelection = visible.reduce((min, obj) => obj.index < min.index ? obj : min);

      if (newSelection === currentSelection) return;

      if (currentSelection) {
        currentSelection.sidebarEl.classList.remove("selected");
      }
      currentSelection = newSelection;
      currentSelection.sidebarEl.classList.add("selected");

      const newUrl = `${window.location.href.split("#")[0]}#${currentSelection.id}`;
      window.history.replaceState(null, null, newUrl);
    });

    this.titles.forEach(title => observer.observe(title.el));
  }
}

export const setup = () => {
  const formShowEdit = document.getElementById("powerwiki__page__edit");
  if (!formShowEdit) return;

  addCtrlKeyListener("e", e => formShowEdit.click());

  new TitleSidebar(
    document.querySelector(".powerwiki__page"),
    document.querySelector(".powerwiki__sidebar__inner"),
  );
};
