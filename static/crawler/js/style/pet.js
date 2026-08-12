export function initPixelPets(imgSrc, options = {}) {
    // default sprite: a small self-drawn SVG mouse (data URI, no external
    // asset needed) - pass your own imgSrc (e.g. a static file path) to
    // override with a real image instead.
    const DEFAULT_SRC = "data:image/svg+xml;utf8," + encodeURIComponent(`
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 20" width="32" height="20">
            <ellipse cx="16" cy="12" rx="14" ry="7" fill="#8b4513"/>
            <circle cx="6" cy="4" r="3" fill="#e0a15a"/>
            <circle cx="12" cy="4" r="3" fill="#e0a15a"/>
            <circle cx="6" cy="10" r="1.5" fill="#000"/>
            <path d="M 28 12 Q 34 8 30 4" stroke="#8b4513" stroke-width="1.5" fill="none"/>
        </svg>
    `);

    const src = imgSrc || DEFAULT_SRC;

    const GRAVITY = options.gravity || 0.05;
    const FRICTION = 0.4;
    const BOUNCE = 0.2;
    const MOUSE_W = options.width || 100;
    const MOUSE_H = options.height || 80;
    const MAX_MICE = options.maxMice || 8;

    // full-viewport overlay: doesn't block clicks on the rest of the page,
    // except on the mice themselves (pointer-events: auto on each img)
    const overlay = document.createElement('div');
    overlay.style.position = 'fixed';
    overlay.style.top = '0';
    overlay.style.left = '0';
    overlay.style.width = '100vw';
    overlay.style.height = '100vh';
    overlay.style.pointerEvents = 'none';
    overlay.style.zIndex = '9999';
    document.body.appendChild(overlay);

    const mice = []; // starts empty - mice are added via addMouse()

    function makeMouseEl() {
        const img = document.createElement('img');
        img.src = src;
        img.style.position = 'fixed';
        img.style.width = `${MOUSE_W}px`;
        img.style.height = `${MOUSE_H}px`;
        img.style.pointerEvents = 'auto';
        img.style.cursor = 'grab';
        img.style.userSelect = 'none';
        img.style.transformOrigin = 'center center';
        img.draggable = false;
        overlay.appendChild(img);
        return img;
    }

    function attachDragHandlers(m) {
        m.el.addEventListener('mousedown', (e) => {
            activeMouse = m;
            m.dragging = true;
            m.falling = false;
            m.rot = 0;
            m.el.style.cursor = 'grabbing';
            m.dragOffX = e.clientX - m.x;
            m.dragOffY = e.clientY - m.y;
            m.vx = 0;
            m.vy = 0;
            e.preventDefault();
        });
    }

    function addMouse() {
        if (mice.length >= MAX_MICE) return null;

        const m = {
            x: Math.random() * Math.max(1, window.innerWidth - MOUSE_W),
            y: 0,
            vx: (Math.random() - 0.5) * 4, // small random horizontal kick so stacked mice spread out a bit
            vy: 0,
            rot: 0,
            falling: true,
            dragging: false,
            dragOffX: 0,
            dragOffY: 0,
            el: null,
        };
        m.el = makeMouseEl();
        attachDragHandlers(m);
        mice.push(m);
        return m;
    }

    function rectsOverlap(a, b) {
        return (
            a.x < b.x + MOUSE_W &&
            a.x + MOUSE_W > b.x &&
            a.y < b.y + MOUSE_H &&
            a.y + MOUSE_H > b.y
        );
    }

    // resolves a collision between two mice by pushing them apart along
    // whichever axis has the smaller overlap (standard AABB separation),
    // instead of only ever snapping vertically like the old stacking logic
    function resolveCollision(a, b) {
        const aCenterX = a.x + MOUSE_W / 2;
        const aCenterY = a.y + MOUSE_H / 2;
        const bCenterX = b.x + MOUSE_W / 2;
        const bCenterY = b.y + MOUSE_H / 2;

        const dx = aCenterX - bCenterX;
        const dy = aCenterY - bCenterY;

        const overlapX = MOUSE_W - Math.abs(dx);
        const overlapY = MOUSE_H - Math.abs(dy);

        if (overlapX <= 0 || overlapY <= 0) return; // not actually overlapping

        const aMovable = !a.dragging;
        const bMovable = !b.dragging;
        if (!aMovable && !bMovable) return;

        if (overlapX < overlapY) {
            // separate horizontally
            const push = overlapX / (aMovable && bMovable ? 2 : 1);
            const dir = dx > 0 ? 1 : -1;
            if (aMovable) a.x += push * dir;
            if (bMovable) b.x -= push * dir;
            // a little bounce off each other horizontally
            if (aMovable) a.vx += 1 * dir;
            if (bMovable) b.vx -= 1 * dir;
        } else {
            // separate vertically (this covers the old "stacking" case too)
            const push = overlapY / (aMovable && bMovable ? 2 : 1);
            const dir = dy > 0 ? 1 : -1;
            if (aMovable) a.y += push * dir;
            if (bMovable) b.y -= push * dir;
            if (dir < 0) { // a is above b -> a rests on b
                if (aMovable) { a.vy = 0; a.falling = false; a.rot = 0; }
            } else {
                if (bMovable) { b.vy = 0; b.falling = false; b.rot = 0; }
            }
        }
    }

    function step() {
        const floorY = window.innerHeight - MOUSE_H;

        for (const m of mice) {
            if (m.dragging) continue;

            m.vy += GRAVITY;
            m.x += m.vx;
            m.y += m.vy;

            if (m.falling) {
                m.rot += m.vx * 1.5;
                m.rot = Math.max(-25, Math.min(25, m.rot));
            }

            if (m.y > floorY) {
                m.y = floorY;
                m.vy *= -BOUNCE;
                if (Math.abs(m.vy) < 1) {
                    m.vy = 0;
                    m.falling = false;
                    m.rot = 0;
                }
                m.vx *= FRICTION;
            }
            if (m.x < 0) { m.x = 0; m.vx *= -BOUNCE; }
            if (m.x > window.innerWidth - MOUSE_W) { m.x = window.innerWidth - MOUSE_W; m.vx *= -BOUNCE; }
        }

        for (let i = 0; i < mice.length; i++) {
            for (let j = i + 1; j < mice.length; j++) {
                if (rectsOverlap(mice[i], mice[j])) {
                    resolveCollision(mice[i], mice[j]);
                }
            }
        }

        for (const m of mice) {
            const squash = m.falling ? Math.min(0.25, Math.abs(m.vy) / 40) : 0;
            const scaleY = 1 - squash;
            const scaleX = 1 + squash * 0.5;

            m.el.style.left = `${m.x}px`;
            m.el.style.top = `${m.y}px`;
            m.el.style.transform = `rotate(${m.rot}deg) scale(${scaleX}, ${scaleY})`;
        }

        requestAnimationFrame(step);
    }

    let activeMouse = null;

    window.addEventListener('mousemove', (e) => {
        if (!activeMouse) return;
        const newX = e.clientX - activeMouse.dragOffX;
        const newY = e.clientY - activeMouse.dragOffY;

        activeMouse.vx = newX - activeMouse.x;
        activeMouse.vy = newY - activeMouse.y;

        activeMouse.x = newX;
        activeMouse.y = newY;
    });

    window.addEventListener('mouseup', () => {
        if (activeMouse) {
            activeMouse.dragging = false;
            activeMouse.falling = true;
            activeMouse.el.style.cursor = 'grab';
        }
        activeMouse = null;
    });

    requestAnimationFrame(step);

    return { addMouse, getCount: () => mice.length, maxMice: MAX_MICE };
}