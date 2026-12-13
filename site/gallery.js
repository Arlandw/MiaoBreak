const photos = document.querySelectorAll("#product img");
const controls = document.querySelector(".views");
const [previous, next] = controls.querySelectorAll("button");
let currentPhoto = 0;

function changePhoto(direction) {
  photos[currentPhoto].hidden = true;
  currentPhoto = (currentPhoto + direction + photos.length) % photos.length;
  const photo = photos[currentPhoto];
  photo.hidden = false;
  const counter = controls.querySelector("output");
  counter.value = String(currentPhoto + 1).padStart(2, "0");
  counter.setAttribute("aria-label", photo.alt);
  controls.style.setProperty("--slide", currentPhoto);
}

previous.onclick = () => changePhoto(-1);
next.onclick = () => changePhoto(1);
controls.onkeydown = event => {
  if (event.key === "ArrowLeft") changePhoto(-1);
  if (event.key === "ArrowRight") changePhoto(1);
};
controls.hidden = false;
