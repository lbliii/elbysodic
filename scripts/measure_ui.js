// Executed in the rendered page by visual_qa.py. Keep intentional rails scrollable.
(inspectPanels=true) => {
  const $all = s => Array.from(document.querySelectorAll(s));
  const rect = e => e.getBoundingClientRect();
  const visible = e => (!e.checkVisibility || e.checkVisibility({visibilityProperty:true})) && rect(e).width > 0 && rect(e).height > 0 && getComputedStyle(e).visibility !== "hidden";
  const key = e => e.id ? "#"+e.id : e.localName + "." + Array.from(e.classList).slice(0,2).join(".");
  const issues = new Set(), warnings = new Set();
  const check = (ok, message) => { if (!ok) issues.add(message); };
  check(document.documentElement.scrollWidth <= innerWidth + 1, "page overflow");
  check($all("h1").filter(visible).length === 1, "expected one visible h1");
  for (const el of $all("img[src]").filter(visible)) {
    check(el.hasAttribute("alt"),"unlabelled image "+key(el));
    if (el.complete) check(el.naturalWidth > 0, "broken image "+key(el));
  }
  const widgets = $all('a[href],button,summary,select,input:not([type=hidden]),textarea,[role=button]').filter(visible);
  // Record the resting state before expanding panels. A filled action is a
  // density signal, including linked artwork, not a pass/fail threshold.
  const actions = widgets.filter(el=>el.closest("main") && el.matches("a,button,summary"));
  const hierarchy = {
    actions: actions.length,
    filled: actions.filter(el=>getComputedStyle(el).backgroundColor !== "rgba(0, 0, 0, 0)").length,
    collapsed: $all("main details:not([open]) > summary").filter(visible).length,
  };
  for (const el of widgets) {
    const r = rect(el), cs = getComputedStyle(el);
    if (r.width<3 || r.height<3) continue;
    if (el.matches("input,textarea,select") && !(el.labels?.length || el.getAttribute("aria-label") || el.getAttribute("aria-labelledby")))
      warnings.add("field name "+key(el));
    if (el.matches("button,summary") && !el.textContent.trim() && !el.getAttribute("aria-label") && !el.getAttribute("aria-labelledby") && !el.title && !el.querySelector("img[alt]"))
      warnings.add("control name "+key(el));
    if (el.matches("button:not(.rb-role),summary") && el.scrollWidth > el.clientWidth+2 && !["auto","scroll"].includes(cs.overflowX))
      warnings.add("clipped "+key(el));
    if (el.matches("button,summary,input[type=search],select") && r.height < 24)
      warnings.add("small "+key(el));
  }
  for (const el of $all("dialog[open],:popover-open,details[open] > [class$=__panel]").filter(visible)) {
    const r=rect(el);
    check(r.left>=-1 && r.right <=innerWidth+1,"offscreen panel "+key(el));
  }
  for (const tab of $all(".rb-room-tabs [aria-current]").filter(visible)) {
    const r=rect(tab), rail=rect(tab.parentElement);
    check(r.left>=rail.left-1 && r.right<=rail.right+1, "selected tab clipped");
  }
  // The local switch follows the post. It must stay quiet in either state,
  // but both the native radio labels and ARIA tabs need real touch targets.
  for (const group of $all(".rb-switch").filter(visible)) {
    const items = Array.from(group.children).filter(visible);
    const selected = items.filter(el => el.matches('[aria-selected=true],label:has(:checked)'));
    check(items.length === 2 && selected.length === 1, "ambiguous mode "+key(group));
    const coarse = matchMedia("(pointer: coarse)").matches;
    if (group.hasAttribute("data-view-switch")) {
      const owner = group.closest("[data-view-group]");
      const panel = owner.querySelector(":scope > [data-view-panel]:not([hidden])");
      const footer = group.closest("footer");
      check(footer && panel && rect(footer).top >= rect(panel).bottom - 1, "post tools precede prose");
      check(items.every(el=>el.querySelector("svg") && el.getAttribute("aria-label") && !el.innerText.trim()),"post toggle needs named icons");
    }
    for (const item of items) {
      const r = rect(item), style = getComputedStyle(item);
      check(r.width >= (coarse ? 44 : 32) && r.height >= (coarse ? 44 : 32), "mode target "+key(item));
      const marked = item.matches("button")
        ? parseFloat(getComputedStyle(item, "::after").borderBottomWidth) > 0
        : style.textDecorationLine.includes("underline");
      check(marked === selected.includes(item), "mode indicator "+key(item));
    }
    if (!matchMedia("(forced-colors: active)").matches) {
      for (const el of [group, ...items]) {
        const style = getComputedStyle(el);
        check(style.backgroundColor === "rgba(0, 0, 0, 0)" && style.borderTopWidth === "0px", "heavy mode "+key(el));
      }
    }
  }
  for (const group of $all("[data-search]").filter(visible)) {
    const input=group.querySelector("input[type=search]"), button=group.querySelector("[type=submit]");
    const r=rect(input), s=rect(button);
    check(Math.abs(r.top-s.top)<1 && Math.abs(r.bottom-s.bottom)<1 && r.right<=s.left, "search misaligned");
    check(r.width>98 && r.height>=42 && input.labels.length>0,"search size or name");
  }
  for (const row of $all(".rb-room-tabs,.rb-header,.rb-switch,.elbysodic-composer-toolbar,.rb-filters").filter(visible)) {
    const cells=Array.from(row.children).filter(el=>visible(el) && getComputedStyle(el).position!=="absolute").map(rect);
    cells.forEach((r,i)=>cells.slice(i+1).forEach(s=>{
      const inRow = Math.min(r.bottom,s.bottom)-Math.max(r.top,s.top)>3;
      if (inRow && Math.min(r.right,s.right)-Math.max(r.left,s.left)>2) issues.add("overlap "+key(row));
      if (inRow && Math.abs(r.top+r.bottom-s.top-s.bottom)>5) warnings.add("centering "+key(row));
    }));
  }
  // Profile selectors are excluded from logs. Never copy editable text or field values.
  const panels=[];
  if (inspectPanels) for (const el of $all("details,[popover]")) {
    if (el.closest("[inert],[aria-hidden=true]")) continue;
    const popover=el.hasAttribute("popover");
    const current=popover ? el.matches(":popover-open") : el.open;
    const parents=[];
    for (let a=el.parentElement;a;a=a.parentElement) {
      if(a.matches("details:not([open])")) parents.unshift(a);
    }
    for (const a of parents) a.open=true;
    if (!current) {
      if(popover) el.showPopover();
      else el.open=true;
    }
    if (visible(el)) {
      const panel=popover ? el : el.querySelector(":scope > [class$=__panel]") || el;
      const r=rect(panel);
      panels.push(key(el));
      if (r.width && (r.left < -2 || r.right>innerWidth+2))
        issues.add("expanded width "+key(panel));
      if(popover && r.height>innerHeight+1) issues.add("panel height "+key(panel));
      if(panel.scrollWidth>panel.clientWidth+3 && getComputedStyle(panel).overflowX!=="auto")
        warnings.add("panel content "+key(panel));
    }
    if(!current) {
      if(popover) el.hidePopover();
      else el.open=false;
    }
    for (const a of parents) a.open=false;
  }
  const overflow = $all("main *").filter(e=>visible(e) && rect(e).right>innerWidth+2 && !e.closest(".rb-room-tabs,[popover]")).slice(0,4).map(key);
  return {issues:[...issues], warnings:[...warnings], overflow, heading:document.querySelector("h1")?.innerText,
    components:[...new Set($all("[class]").filter(visible).flatMap(e=>Array.from(e.classList)))].sort(),
    controls:widgets.length, hierarchy, panels};
}
