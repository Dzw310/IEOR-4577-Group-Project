
    (() => {
      const root = document.getElementById('rd-login-motion');
      const scene = root.querySelector('.rd-scene');
      const title = root.querySelector('.rd-title');
      const letters = Array.from(title.querySelectorAll('span'));
      const symbols = root.querySelector('.rd-symbols');
      const replay = root.querySelector('[data-replay]');
      const pause = root.querySelector('[data-pause]');
      const note = root.querySelector('.rd-note');
      const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
      const characters = '0123456789$%+ABCDEFGHIJKLMNOPQRSTUVWXYZ';
      const word = 'RISK DESK';
      const state = { paused:false, speed:8, glow:1, headline:'Oxanium' };
      let scrambleFrame = 0;
      let pointerFrame = 0;
      let pointer = { x:0,y:0 };
      function restore(saved) {
        const value = saved?.privateContent;
        if (!value || typeof value !== 'object') return;
        if (typeof value.paused === 'boolean') state.paused = value.paused;
        if (typeof value.speed === 'number') state.speed = Math.max(5,Math.min(16,value.speed));
        if (typeof value.glow === 'number') state.glow = Math.max(0,Math.min(1.5,value.glow));
        if (['Oxanium','JetBrains Mono'].includes(value.headline)) state.headline = value.headline;
      }
      restore(window.openai?.widgetState);
      const motionAllowed = () => !state.paused && !reduced.matches && !document.hidden;
      const resetLetters = () => letters.forEach((letter,index) => { letter.textContent=word[index]; });
      function persist() {
        if (!window.openai?.setWidgetState) return;
        Promise.resolve(window.openai.setWidgetState({modelContent:{motion:'login',headline:state.headline,beamSeconds:state.speed},privateContent:{...state}})).catch(() => {});
      }
      function render() {
        const allowed = motionAllowed();
        scene.classList.toggle('rd-off',!allowed);
        root.style.setProperty('--rd-speed',`${state.speed}s`);
        root.querySelector('.rd-spot').style.opacity=String(allowed?state.glow:.25);
        title.style.fontFamily=`'${state.headline}',monospace`;
        pause.textContent=reduced.matches?'系统已减少动态效果':state.paused?'继续动效':'暂停动效';
        pause.disabled=reduced.matches;
        pause.setAttribute('aria-pressed',String(!allowed));
        if (!allowed) { cancelAnimationFrame(scrambleFrame); resetLetters(); }
      }
      function scramble() {
        cancelAnimationFrame(scrambleFrame);
        if (!motionAllowed()) { resetLetters(); return; }
        const start=performance.now();
        let lastTick=-100;
        function tick(now) {
          if (!root.isConnected || !motionAllowed()) { resetLetters(); return; }
          const progress=Math.min((now-start)/850,1);
          if (now-lastTick>=35 || progress===1) {
            letters.forEach((letter,index) => {
              letter.textContent=word[index]===' '||index<Math.floor(progress*word.length)?word[index]:characters[Math.floor(Math.random()*characters.length)];
            });
            lastTick=now;
          }
          if(progress<1) scrambleFrame=requestAnimationFrame(tick); else resetLetters();
        }
        scrambleFrame=requestAnimationFrame(tick);
      }
      const glyphs='0123456789$%+';
      for(let index=0;index<38;index++) {
        const glyph=document.createElement('span');
        glyph.className='rd-glyph';
        glyph.textContent=glyphs[(index*7)%glyphs.length];
        glyph.style.left=`${(index*29)%99}%`;
        glyph.style.setProperty('--fall-time',`${13+index%11}s`);
        glyph.style.setProperty('--fall-delay',`${-(index*1.73)%23}s`);
        symbols.appendChild(glyph);
      }
      scene.addEventListener('pointermove',event => {
        if(event.pointerType==='touch'||!motionAllowed()) return;
        const rect=scene.getBoundingClientRect();
        pointer={x:event.clientX-rect.left,y:event.clientY-rect.top};
        if(pointerFrame) return;
        pointerFrame=requestAnimationFrame(() => {
          scene.style.setProperty('--rd-x',`${pointer.x}px`);
          scene.style.setProperty('--rd-y',`${pointer.y}px`);
          pointerFrame=0;
        });
      });
      replay.addEventListener('click',scramble);
      title.addEventListener('pointerenter',scramble);
      pause.addEventListener('click',() => { state.paused=!state.paused; render(); persist(); });
      root.querySelector('form').addEventListener('submit',event => { event.preventDefault(); scramble(); note.textContent='仅展示登录动效，未发起登录或连接账户。'; });
      reduced.addEventListener('change',render);
      document.addEventListener('visibilitychange',render);
      window.addEventListener('openai:set_globals',event => { const saved=event.detail?.globals?.widgetState; if(saved) { restore(saved); render(); } });
      render();
      scramble();
      if (globalThis.Tweak) {
        const tweak=new Tweak({container:root,onChange:() => { render(); persist(); }});
        tweak.addSelect(state,'headline',{label:'标题字体',options:['Oxanium','JetBrains Mono']});
        tweak.addSlider(state,'speed',{label:'光束周期',min:5,max:16,step:1,unit:'s'});
        tweak.addSlider(state,'glow',{label:'Spotlight 强度',min:0,max:1.5,step:.1});
      }
    })();
