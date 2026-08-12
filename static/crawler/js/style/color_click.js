document.addEventListener("click", (e) => {
  const numberOfParticles = 20;

  for (let i = 0; i < numberOfParticles; i++) {
    const particle = document.createElement("div");

    // style directly in JS
    particle.style.position = "fixed";
    particle.style.left = `${e.clientX}px`;
    particle.style.top = `${e.clientY}px`;
    particle.style.width = "8px";
    particle.style.height = "8px";
    particle.style.pointerEvents = "none";

    // pixel-ish look
    particle.style.borderRadius = "2px";

    // random color
    particle.style.backgroundColor = `hsl(${Math.random() * 360}, 100%, 50%)`;

    document.body.appendChild(particle);

    // random direction
    const dx = (Math.random() - 0.5) * 200;
    const dy = (Math.random() - 0.5) * 200;

    // JS animation (NO CSS KEYFRAMES)
    particle.animate(
      [
        {
          transform: "translate(0, 0) scale(1)",
          opacity: 1,
        },
        {
          transform: `translate(${dx}px, ${dy}px) scale(0)`,
          opacity: 0,
        },
      ],
      {
        duration: 600,
        easing: "ease-out",
        fill: "forwards",
      }
    ).onfinish = () => {
      particle.remove();
    };
  }
});