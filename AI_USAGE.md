# AI Usage

## Kullandığınız araçlar ve hangi işler için kullandığınız
Claude Code, genel proje kapsamında.

## En önemli 3-5 prompt'unuz (veya konuşmalardan ilgili bölümler)
1. Soru sorulduğunda ilk planlama yap ve izin verilene dek kod değişikliği yapma.
2. Cevapları kısa ve basit tut, sorulan sorunun ötesine geçme. Fikir olarak sun ama ne cevap ver ne de kod değişikliği yap.
3. Neden bu kararı verdiğini anlat. Açıklamadan ve izin verilmeden bir şey yapma.

## AI'ın yanlış, eksik veya riskli önerdiği yerler: bunları nasıl fark ettiniz ve nasıl düzelttiniz?
Eğer AI'a kurallar konmadan prompt verilirse 1 kerede tüm kodu yazmaya çalışıyor. Çok yazarsa ona tanımlanan sınırların dışına çıkıyor ve gereği olmayan soruları çözmeye çalışıyor.
Bu sorunla planlama aşamasında birçok kez karşılaştım. Temel kuralları teker teker anlayıp ilerlemeye çalışırken, kendince aniden kod yazmaya başlayıp sildiği durumlar oldu. Kurallardan birine bakmaktayken hepsini birleştirip yapmaya çalıştığı da oldu.
Bu nedenle, prompt'larda detaylı context verilmesi ve sadece belli işleri yapmasının istenmesi gerekiyor. Problemi ne kadar küçük parçalara ayırabilirsek o kadar iyi. Bu şekilde hem gerekmeyen yeni problemler üretip çözmeye çalışmıyor, sadece istenilen sorunu çözüyor hem de daha az kod çıktısı verdiğinden daha kolay okunup anlaşılıyor.

## AI çıktısını nasıl doğruladınız? (test, kod inceleme, manuel kontrol vb.)
Okuyarak kod inceleme ve sonrasında CLI üzerinden curl kullanarak ve web sitesi üzerinden manuel test ederek.

## Bilinçli olarak AI kullanmadığınız kısımlar (varsa) ve nedeni
Hayır. Problemi anlamak için, sistem üzerinde düşünmek ve dizayn etmek için ve kodlama için Claude Code'dan destek alıp soru cevap şeklinde ilerledim. Karar verilecek yerlerde danışıp iyi ve kötü yanlarını söylemesini istedim, onun verdiği fikirlere de kendim iyi ve kötü olduğunu düşündüğüm yanlarını söyleyerek birlikte fikir yürütmeye çalıştım.
Hassas bir konu olmadığından AI kullanmanın bir zararı olmamalı.
