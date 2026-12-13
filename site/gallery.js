const gallery = document.querySelector("#product");
const photos = gallery ? Array.from(gallery.querySelectorAll("img")) : [];
const controls = document.querySelector(".views");

if (gallery && photos.length && controls) {
  const [previous, next] = controls.querySelectorAll("button");
  const counter = controls.querySelector("output");
  let currentPhoto = 0;

  function syncPhotos(index, direction) {
    photos.forEach((img, i) => {
      img.hidden = false;
      img.classList.remove("is-active", "is-before", "is-after");
      if (i === index) {
        img.classList.add("is-active");
        img.setAttribute("aria-hidden", "false");
      } else {
        const before = direction > 0 ? i === (index - 1 + photos.length) % photos.length : i < index;
        img.classList.add(before ? "is-before" : "is-after");
        img.setAttribute("aria-hidden", "true");
      }
    });
  }

  gallery.classList.add("ready");
  syncPhotos(0, 1);

  function changePhoto(direction) {
    currentPhoto = (currentPhoto + direction + photos.length) % photos.length;
    const photo = photos[currentPhoto];
    syncPhotos(currentPhoto, direction);
    counter.value = String(currentPhoto + 1).padStart(2, "0");
    counter.setAttribute("aria-label", photo.alt);
    counter.classList.remove("tick");
    void counter.offsetWidth;
    counter.classList.add("tick");
    controls.style.setProperty("--slide", currentPhoto);
  }

  previous.onclick = () => changePhoto(-1);
  next.onclick = () => changePhoto(1);
  controls.onkeydown = event => {
    if (event.key === "ArrowLeft") changePhoto(-1);
    if (event.key === "ArrowRight") changePhoto(1);
  };
  controls.hidden = false;
}

// Progressive scroll-reveal for architectural sections
if ("IntersectionObserver" in window && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
  const targets = document.querySelectorAll(".scene figcaption, #keymap .wrap, .chapter");
  document.documentElement.classList.add("has-motion");
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (entry.isIntersecting) {
        entry.target.classList.add("in");
        observer.unobserve(entry.target);
      }
    }
  }, { rootMargin: "0px 0px -8% 0px", threshold: 0.06 });
  targets.forEach(el => {
    el.classList.add("reveal");
    if (el.getBoundingClientRect().top < window.innerHeight * 0.92) {
      el.classList.add("in");
    } else {
      observer.observe(el);
    }
  });
}
