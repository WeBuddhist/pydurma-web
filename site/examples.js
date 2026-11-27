// Small examples to try the page: classical texts (public domain), with a few
// differences between the editions (variants, spelling, typical OCR errors).

export const EXAMPLES = {
  bo: [
    { name: "Edition A", text: "བདེ་གཤེགས་ཆོས་ཀྱི་སྐུ་མངའ་སྲས་བཅས་དང་། །ཕྱག་འོས་ཀུན་ལའང་གུས་པར་ཕྱག་འཚལ་ཏེ། །བདེ་གཤེགས་སྲས་ཀྱི་སྡོམ་ལ་འཇུག་པ་ནི། །ལུང་བཞིན་མདོར་བསྡུས་ནས་ནི་བརྗོད་པར་བྱ། །" },
    { name: "Edition B", text: "བདེ་གཤེགས་ཆོས་ཀྱི་སྐུ་མངའ་སྲས་བཅས་དང་། །ཕྱག་འོས་ཀུན་ལ་ཡང་གུས་པར་ཕྱག་འཚལ་ཏེ། །བདེ་གཤེགས་སྲས་ཀྱི་སྡོམ་ལ་ཇུག་པ་ནི། །ལུང་བཞིན་མདོར་བསྡུས་ནས་ནི་བརྗོད་པར་བྱ། །" },
    { name: "OCR", text: "བདེ་གཤེགས་ཆོས་ཀྱི་སྐུ་མངའ་སྲས་བཅས་དང་། །ཕྱག་འོས་ཀུན་ལའང་གུས་བར་ཕྱག་འཚལ་ཏེ། །བདེ་གཤེགས་སྲས་ཀྱི་སྡོམ་ལ་འཇུག་པ་ནི། །ལུང་བཞིན་མདོར་བསྡུས་ནམ་ནི་བརྗོད་པར་བྱ། །" },
  ],
  sa: [
    { name: "Edition A", text: "dharmakṣetre kurukṣetre samavetā yuyutsavaḥ |\nmāmakāḥ pāṇḍavāś caiva kim akurvata sañjaya ||" },
    { name: "Edition B", text: "dharmmakṣetre kurukṣetre samāgatā yuyutsavaḥ |\nmāmakāḥ pāṇḍavāś caiva kim akurvata saṃjaya ||" },
    { name: "OCR", text: "dhkarmakṣetre kurukṣetre samavetā yuyutsavas\nmāmakāḥ pāṇḍavāś caiva kim akurvata sajjaya ||" },
  ],
  zh: [
    { name: "Edition A", text: "如是我聞：一時，佛在舍衛國祇樹給孤獨園，與大比丘衆千二百五十人俱。" },
    { name: "Edition B", text: "如是我聞。一時佛住舍衛國祇樹給孤獨園。與大比丘眾千二百五十人俱。" },
    { name: "OCR", text: "如是我聞一時佛在舍衛國祇樹給孤獨園與大比丘眾千二百五十人俱" },
  ],
};
