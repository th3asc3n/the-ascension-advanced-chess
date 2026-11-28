"""Request normal-window maximization; dummy-driver tests never touch the desktop."""


def maximize_display(pygame_module, window_factory=None):
    if pygame_module.display.get_driver() == "dummy":
        return False
    factory = window_factory or pygame_module.Window.from_display_module
    window = factory()
    window.maximize()
    return True
