#include <stdio.h>
#include <signal.h>
#include <wiringPi.h>

/* BCM numbering and active-low common-anode RGB, matching rgb.c. */
#define RED 21
#define BLUE 20
#define GREEN 19

static volatile sig_atomic_t stopping = 0;

static void on_signal(int signal_number)
{
    (void)signal_number;
    stopping = 1;
}

static void color(int red, int green, int blue)
{
    digitalWrite(RED, red ? LOW : HIGH);
    digitalWrite(GREEN, green ? LOW : HIGH);
    digitalWrite(BLUE, blue ? LOW : HIGH);
}

int main(void)
{
    if (wiringPiSetupGpio() < 0) {
        fprintf(stderr, "wiringPiSetupGpio failed\n");
        return 1;
    }
    pinMode(RED, OUTPUT);
    pinMode(GREEN, OUTPUT);
    pinMode(BLUE, OUTPUT);
    color(0, 0, 0);
    signal(SIGINT, on_signal);
    signal(SIGTERM, on_signal);

    /* One command per line from the camera process. EOF turns everything off. */
    char command[32];
    while (!stopping && fgets(command, sizeof(command), stdin)) {
        switch (command[0]) {
        case 'R': color(1, 0, 0); break;
        case 'B': color(0, 0, 1); break;
        default:  color(0, 0, 0); break;
        }
    }
    color(0, 0, 0);
    return 0;
}
