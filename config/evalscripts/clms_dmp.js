//VERSION=3
function setup() {
  return {
    input: ["DMP", "dataMask"],
    output: [{ id: "default", bands: 2, sampleType: "FLOAT32" }],
  };
}

function evaluatePixel(sample) {
  return [sample.DMP, sample.dataMask];
}
