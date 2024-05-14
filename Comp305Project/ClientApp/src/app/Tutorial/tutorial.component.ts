import { Component } from '@angular/core';

@Component({
  selector: 'app-tutorial-component',
  templateUrl: './tutorial.component.html',
  styleUrls: ['./tutorial.component.css']
})
export class TutorialComponent {
  public currentCount = 0;

  toggleSection(sectionId: string): void {
    const section = document.getElementById(sectionId + "-section");
    if (section) {
      if (section.style.display === "none") {
        section.style.display = "block";
      } else {
        section.style.display = "none";
      }
    }
  }
}
