// SÖVE — stopper (limit anahtarı) tanıma firmware'i · MKS GEN L V1.0 (ATmega2560, 16 MHz)
// Kartın 6 endstop pinini dahili pull-up ile okur, 115200 baud'da 50 ms'de bir yazar:
//   "S d3 d2 d14 d15 d18 d19"   (her biri 0/1 = pinin ham seviyesi)
// Hiçbir motor sürmez: tüm sürücü EN pinleri HIGH (kapalı), MOSFET çıkışları (D8/D9/D10) LOW.
// GRBL'e dönmek: ../firmware/grbl.hex yeniden yüklenir.
#include <avr/io.h>
#include <util/delay.h>

static void tx(char c) { while (!(UCSR0A & (1 << UDRE0))); UDR0 = c; }
static void txs(const char *s) { while (*s) tx(*s++); }

int main(void) {
  // Güvenlik: sıcak tel (D8=PH5), D9=PH6, D10=PB4 kapalı
  DDRH |= (1 << 5) | (1 << 6); PORTH &= ~((1 << 5) | (1 << 6));
  DDRB |= (1 << 4);            PORTB &= ~(1 << 4);
  // Sürücüleri kapat (EN aktif-LOW): X D38=PD7, Y D56=PF2, Z D62=PK0, E0 D24=PA2, E1 D30=PC7
  DDRD |= (1 << 7); PORTD |= (1 << 7);
  DDRF |= (1 << 2); PORTF |= (1 << 2);
  DDRK |= (1 << 0); PORTK |= (1 << 0);
  DDRA |= (1 << 2); PORTA |= (1 << 2);
  DDRC |= (1 << 7); PORTC |= (1 << 7);

  // Endstop pinleri giriş + pull-up: D3=PE5 D2=PE4 D14=PJ1 D15=PJ0 D18=PD3 D19=PD2
  DDRE &= ~((1 << 5) | (1 << 4)); PORTE |= (1 << 5) | (1 << 4);
  DDRJ &= ~((1 << 1) | (1 << 0)); PORTJ |= (1 << 1) | (1 << 0);
  DDRD &= ~((1 << 3) | (1 << 2)); PORTD |= (1 << 3) | (1 << 2);

  // UART0 115200 (U2X, UBRR=16 — GRBL ile aynı)
  UCSR0A = (1 << U2X0); UBRR0H = 0; UBRR0L = 16;
  UCSR0B = (1 << TXEN0); UCSR0C = (1 << UCSZ01) | (1 << UCSZ00);

  _delay_ms(50);
  txs("\r\nSTOPPER_TEST v1 pins D3 D2 D14 D15 D18 D19\r\n");
  for (;;) {
    uint8_t v[6] = {
      (PINE >> 5) & 1, (PINE >> 4) & 1,
      (PINJ >> 1) & 1, (PINJ >> 0) & 1,
      (PIND >> 3) & 1, (PIND >> 2) & 1,
    };
    tx('S');
    for (uint8_t i = 0; i < 6; i++) { tx(' '); tx('0' + v[i]); }
    txs("\r\n");
    _delay_ms(50);
  }
}
